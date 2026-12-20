#!/usr/bin/env python3
"""Pomiar A/B powtórnych żądań strony PageVM Light.

Uruchom w katalogu aplikacji poleceniem python3 -B bench/http_ab.py
Dodaj --stdout, aby zobaczyć JSON bez zapisu pliku.
"""
import argparse
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import secrets
import statistics
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import server

PAIRS, CALLS, WARM = 12, 25, 4
MAX_WALL, TIMEOUT, MAX_BODY = 60, 3, 4 * 1024 * 1024
INPUTS = ('server.py', 'portable.py', 'ui/index.html', 'ui/style.css',
          'ui/engine.js', 'ui/app.js')
HEADERS = ('Content-Type', 'Content-Length', 'Content-Security-Policy',
           'X-Frame-Options', 'Cache-Control', 'X-Content-Type-Options',
           'Cross-Origin-Resource-Policy', 'Referrer-Policy')
LIMITS = dict(min_gain_pct=5, min_pairs_won=9, max_median_cpu_increase_pct=15,
              max_batch_mean_ms=25, allowed_errors=0, max_total_s=MAX_WALL,
              request_timeout_s=TIMEOUT, max_inflight=1, max_body_bytes=MAX_BODY)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def manifest():
    files = {}
    for name in INPUTS:
        p = ROOT / name
        if p.resolve() != p or not p.is_file() or p.stat().st_size > MAX_BODY:
            raise ValueError('Brak pliku źródłowego lub niedozwolony plik.')
        files[name] = sha(p.read_bytes())
    return files


class Probe(server.Handler):
    """Wyłącznie GET / z klienta testowego. Bez aktywnej sesji i komend."""
    def do_GET(self):
        if self.path != '/' or self.headers.get_all('X-Probe') != [self.server.secret]:
            return self.reply(403, {})
        super().do_GET()

    def do_POST(self):
        self.reply(403, {})


class Site(server.ThreadingHTTPServer):
    internal = False
    mode = 'B'
    headers = None

    @property
    def page(self):
        return server.page() if self.mode == 'A' else self.cached


def get(site):
    c = http.client.HTTPConnection('127.0.0.1', site.server_port, timeout=TIMEOUT)
    with contextlib.closing(c):
        c.request('GET', '/', headers={'X-Probe':site.secret, 'Connection':'close'})
        with c.getresponse() as r:
            headers = tuple(r.headers.get_all(h) for h in HEADERS)
            if r.status != 200 or any(not v or len(v) != 1 for v in headers):
                raise ValueError('Błąd HTTP lub brak nagłówków.')
            if r.getheader('Cache-Control') != 'no-store' or not r.getheader('Content-Security-Policy'):
                raise ValueError('Naruszenie reguł pamięci podręcznej lub CSP.')
            if site.headers is None:
                site.headers = headers
            if site.headers != headers or sha(r.read(MAX_BODY + 1)) != site.digest:
                raise ValueError('Zmiana nagłówków lub treści odpowiedzi.')


def batch(site, mode, n, result, deadline):
    site.mode = mode
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    for _ in range(n):
        if time.monotonic() >= deadline:
            raise TimeoutError('Przekroczono czas badania.')
        result['attempts'] += 1
        get(site)
        result['completed'] += 1
    return dict(wall_ns=time.perf_counter_ns() - start, cpu_ns=time.process_time_ns() - cpu)


def describe(data):
    a, _, b = statistics.quantiles(data, n=4, method='inclusive')
    return {k: round(v, 5) for k,v in zip(('min','q1','median','q3','max'),
                                         (min(data),a,statistics.median(data),b,max(data)))}


def summarize(samples):
    def series(mode, metric):
        return [s[mode][metric] / CALLS / 1e6 for s in samples]

    a, b = [series(m, 'wall_ns') for m in 'AB']
    ca, cb = [series(m, 'cpu_ns') for m in 'AB']
    if min(a + b + ca + cb) <= 0:
        raise ValueError('Rozdzielczość zegara jest niewystarczająca.')
    gains = [100 * (x-y) / x for x,y in zip(a,b)]
    cpu_change = 100 * (statistics.median(cb) / statistics.median(ca) - 1)
    wins = sum(d > 0 for d in gains)
    passed = (statistics.median(gains) >= LIMITS['min_gain_pct']
              and wins >= LIMITS['min_pairs_won']
              and cpu_change <= LIMITS['max_median_cpu_increase_pct']
              and max(b) <= LIMITS['max_batch_mean_ms'])
    return dict(wall_ms_per_request={'A':describe(a),'B':describe(b)},
                cpu_ms_per_request={'A':describe(ca),'B':describe(cb)},
                paired_wall_reduction_pct=describe(gains), faster_pairs_B=wins,
                median_process_cpu_change_pct=round(cpu_change, 3),
                result='budget_met' if passed else 'inconclusive_or_budget_missed')


def run():
    t = time.monotonic()
    result = dict(
        name='GET / · PageVM Light', platform=platform.system()+' '+platform.machine(),
        python=platform.python_version(), version=server.VERSION, pairs=PAIRS,
        requests_per_batch=CALLS, warmup='ABBA × 4 GET na blok, po 8 na wariant',
        A='Testowy wariant składający stronę przez server.page() dla każdego GET.',
        B='Bieżący wariant Light składający tę samą stronę raz przy starcie usługi.',
        measurement='Wspólny lokalny serwer i port. Nowe połączenie na żądanie. '
                    'Kolejność par AB, BA na zmianę. Zegar procesora obejmuje klienta, '
                    'serwer i weryfikację SHA-256. Próby są sekwencyjne.',
        scope='12 par służy do obserwacji zmienności na współdzielonym komputerze. '
              'Kwartyle dotyczą średnich z bloków. Pomiar wyklucza start procesu, '
              'renderowanie, maszynę wirtualną i historyczne wersje aplikacji.',
        limits=LIMITS, attempts=0, completed=0, errors=0,
        samples=[], complete=False)
    try:
        result['sources_sha256'] = manifest()
        with Site(('127.0.0.1', 0), Probe) as site:
            site.secret = secrets.token_hex(24)
            start = time.perf_counter_ns()
            site.cached = server.page()
            result['prepare_B_ns'] = time.perf_counter_ns() - start
            if not 0 < len(site.cached) <= MAX_BODY:
                raise ValueError('Rozmiar strony poza limitem.')
            site.digest = sha(site.cached)
            result['body_sha256'], result['bytes'] = site.digest, len(site.cached)
            thread = threading.Thread(target=site.serve_forever,args=(.01,),daemon=True)
            thread.start()
            try:
                for mode in 'ABBA':
                    batch(site, mode, WARM, result, t + MAX_WALL)
                for i in range(PAIRS):
                    pair = dict(order='AB' if i % 2 == 0 else 'BA')
                    result['samples'].append(pair)
                    for mode in pair['order']:
                        pair[mode] = batch(site, mode, CALLS, result, t + MAX_WALL)
                result['compared_headers'] = HEADERS
                result['headers_sha256'] = sha(json.dumps(site.headers).encode())
            finally:
                site.shutdown()
                thread.join(2)
        if manifest() != result['sources_sha256'] or time.monotonic()-t > MAX_WALL:
            raise ValueError('Źródła zmieniły się podczas próby lub przekroczono czas.')
        result['summary'] = summarize(result['samples'])
        result['complete'] = True
    except Exception as exc:
        result['errors'] += 1
        result['error_type'] = type(exc).__name__
    result['total_seconds'] = round(time.monotonic() - t, 3)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--stdout', action='store_true')
    args = cli.parse_args()
    result = run()
    body = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)+'\n'
    if args.stdout:
        print(body, end='')
    else:
        target = Path(__file__).with_name('http-ab.json')
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=target.parent, delete=False) as f:
            f.write(body)
        os.replace(f.name, target)
        print(json.dumps(result.get('summary', {'error':result.get('error_type')})))
    return 0 if result['complete'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
