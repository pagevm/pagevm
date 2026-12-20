"""Small, in-container cgroup v2 probe. No user files or Chrome URLs in reports."""
import json
from pathlib import Path
import statistics
import sys
import time

GROUP = Path('/sys/fs/cgroup')
LABELS = {'home','writer','calc','browser','restore','work'}


def counters(name):
    return {k:int(v) for k,v in (line.split() for line in (GROUP/name).read_text().splitlines())}


def pss():
    total, valid = 0, True
    for p in Path('/proc').glob('[0-9]*/smaps_rollup'):
        try:
            total += int(next(l for l in p.read_text().splitlines() if l.startswith('Pss:')).split()[1])
        except (FileNotFoundError,ProcessLookupError):
            continue
        except (OSError,StopIteration):
            valid = False
    return round(total / 1024, 2) if valid else None


def measure(label):
    if label not in LABELS:
        raise ValueError('Nieznany etap')
    if not (GROUP/'cpu.stat').is_file() or not (GROUP/'memory.current').is_file():
        raise SystemExit('Pomiar wymaga prywatnego cgroup v2.')
    initial = pss()
    rows = []
    start = time.monotonic()
    for i in range(13):
        time.sleep(max(0,start+i-time.monotonic()))
        cpu = counters('cpu.stat')['usage_usec']
        mem = counters('memory.stat')
        current = int((GROUP/'memory.current').read_text())
        rows.append([round(time.monotonic(),5),cpu,current,mem['anon'],mem['file'],mem['shmem']])
    dt = rows[-1][0] - rows[0][0]
    return dict(label=label, seconds=round(dt,3), samples=len(rows),
        pss_mib_start=initial, pss_mib_end=pss(),
        cpu_percent_one_core=round((rows[-1][1]-rows[0][1])/dt/10000,2),
        memory_mib_mean=round(statistics.fmean(r[2] for r in rows)/2**20,2),
        memory_mib_max=round(max(r[2] for r in rows)/2**20,2),
        anonymous_mib_mean=round(statistics.fmean(r[3] for r in rows)/2**20,2),
        columns=['clock_seconds','cpu_usage_usec','memory_bytes','anon_bytes','file_bytes','shmem_bytes'],
        series=rows)


def combine(services):
    if len(services)!=2 or services[0]['label']!=services[1]['label']:
        raise ValueError('Oczekiwano dwóch pomiarów dla tego samego etapu.')
    overlap=min(r['series'][-1][0] for r in services)-max(r['series'][0][0] for r in services)
    if overlap < 8 or any(r['samples']!=13 or r['seconds']<11.85 for r in services):
        raise ValueError('Niedostateczny wspólny czas obserwacji. Powtórz pomiar.')
    result={'stage':services[0]['label'], 'overlap_seconds':round(overlap,3),
            'method':'Linux cgroup v2, desktop + gateway, includes probes and service healthchecks',
            'services':dict(zip(('desktop','gateway'),services))}
    for key in ('cpu_percent_one_core','memory_mib_mean','anonymous_mib_mean','pss_mib_start','pss_mib_end'):
        vals = [r[key] for r in services]
        result[key] = round(sum(vals),2) if None not in vals else None
    return result


if __name__ == '__main__':
    if sys.argv[1] == 'sum':
        data = combine([json.loads(row) for row in sys.stdin if row.strip()])
        print(f"CPU {data['cpu_percent_one_core']:.2f}% rdzenia, RAM {data['memory_mib_mean']:.2f} MiB (cgroup v2)",file=sys.stderr)
    else:
        data = measure(sys.argv[1])
    print(json.dumps(data,ensure_ascii=False))
