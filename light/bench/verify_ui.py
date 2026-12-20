#!/usr/bin/env python3
"""Smoke test of PageVM Light. Requires Python Playwright and Chromium.
PAGEVM_CHROMIUM=/path/to/chromium python3 light/bench/verify_ui.py
"""
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import platform
import re
import socket
import subprocess
import tempfile
import time

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
REPORT = Path(__file__).with_name('smoke.json')
result = {'os': platform.system(), 'arch': platform.machine(),
          'browser': 'Chromium headless', 'checks': [], 'widths': {}}
stage = 'bootstrap'


def check(name, passed):
    global stage
    stage = name
    if not passed:
        raise AssertionError(name)
    result['checks'].append(name)
    print('OK', name, flush=True)


@contextmanager
def bridge():
    with tempfile.TemporaryDirectory(prefix='pagevm-smoke-') as home:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        args = [str(ROOT / 'pagevm'), '--port', str(port)]
        env = dict(os.environ, PAGEVM_HOME=home, PYTHONDONTWRITEBYTECODE='1')
        proc = subprocess.Popen(args + ['--no-browser', 'start'], cwd=ROOT, env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        try:
            path = Path(home) / f'bridge-{port}.json'
            for _ in range(100):
                if proc.poll() is not None or path.is_file():
                    break
                time.sleep(.05)
            check('bridge_started', path.is_file() and proc.poll() is None)
            key = json.loads(path.read_text())['token']

            def post(op, auth=True):
                conn = http.client.HTTPConnection('127.0.0.1', port, timeout=6)
                headers = {'Content-Type': 'application/json'}
                if auth:
                    headers['Authorization'] = 'Bearer ' + key
                try:
                    body = json.dumps({'steps': [{'op': op}]})
                    conn.request('POST', '/v1/run', body, headers)
                    return conn.getresponse().status
                finally:
                    conn.close()

            def cli(*commands, stdin=''):
                run = subprocess.run([*args, *commands], input=stdin, cwd=ROOT, env=env,
                                     text=True, capture_output=True, timeout=25, check=True)
                return run.stdout if stdin or commands[0]=='report' else json.loads(run.stdout)

            check('no_token_403', post('sum', False) == 403)
            check('unsupported_op_400', post('unknown') == 400)
            check('no_viewer_409', post('sum') == 409)
            yield f'http://127.0.0.1:{port}/#{key}', cli
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def mobile(page, name):
    page.set_viewport_size({'width': 390, 'height': 844})
    width = page.evaluate('document.documentElement.scrollWidth')
    result['widths'][name] = width
    check('viewport_390_' + name, width <= 390)
    page.set_viewport_size({'width': 1280, 'height': 820})


def compact(page, selector):
    return ''.join(page.inner_text(selector).split())


def smoke(browser):
    global stage
    errors = []

    def tab():
        page = browser.new_page(viewport={'width': 1280, 'height': 820}, locale='pl-PL')
        page.on('pageerror', lambda e: errors.append(type(e).__name__))
        page.set_default_timeout(6000)
        return page

    stage = 'offline'
    page = tab()
    page.context.set_offline(True)
    page.goto((ROOT / 'PageVM.html').as_uri())
    page.wait_for_selector('body[data-ready=true]')
    check('file_offline_sheet', '1400,00' in compact(page, '#total'))
    mobile(page, 'sheet')
    page.click('#demo')
    check('file_demo', '1400,00' in compact(page, '#summary'))
    mobile(page, 'notes')
    page.fill('#editor', 'Zażółć gęślą jaźń')
    page.reload()
    page.wait_for_selector('body[data-ready=true]')
    page.click('[data-tab=notes]')
    check('file_note_reload', page.input_value('#editor') == 'Zażółć gęślą jaźń')
    page.close()

    stage = 'bridge'
    with bridge() as (url, cli):
        page = tab()
        page.goto(url)
        page.wait_for_selector('body[data-ready=true]')
        for _ in range(20):
            if cli('status')['connected']:
                break
            time.sleep(.1)
        check('cli_connected', cli('status')['connected'] and '#' not in page.url)
        demo = cli('demo')
        check('cli_demo', demo['ok'] and demo['active'] == 'notes' and
              demo['amountCents'] == 140000 and '1400,00' in compact(page, '#summary'))
        timer = cli('install', 'timer')
        check('cli_timer', timer['active'] == 'timer' and page.inner_text('#time') == '05:00')
        page.set_input_files('#file', ROOT / 'light/examples/projekt.csv')
        page.click('#usecsv')
        check('csv_450', '450,00' in compact(page, '#total'))
        shell = cli('shell', stdin='sum\nexit\n')
        check('cli_shell_sum', bool(re.search(r'"amountCents"\s*:\s*45000', shell)))
        pkg = cli('install', 'light/examples/wycena.html')
        check('cli_html_waits_for_launch', pkg['active'].startswith('p-') and
              page.is_visible('#launch') and not page.locator('#plugin').count())
        page.click('#launch')
        plugin = page.frame_locator('#plugin')
        out = plugin.locator('#result')
        out.wait_for()
        check('html_sandbox', page.get_attribute('#plugin', 'sandbox') == 'allow-scripts')
        page.click('#shareAmount')
        expect(out).to_contain_text('495,00')
        expect(page.locator('#received')).to_contain_text('495,00')
        check('html_roundtrip_10pct', True)
        plugin.locator('#rate').fill('20')
        expect(out).to_contain_text('540,00')
        expect(page.locator('#received')).to_contain_text('540,00')
        check('html_roundtrip_20pct', True)
        mobile(page, 'html')
        page.reload()
        page.wait_for_selector('body[data-ready=true]')
        page.click('[data-tab=sheet]')
        check('bridge_data_reload', '450,00' in compact(page, '#total'))
        check('bridge_timer_reload', page.is_visible('[data-tab=timer]'))
        page.close()
    check('no_uncaught_page_errors', not errors)


def main():
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM') or None,
                                         headless=True, args=['--disable-dev-shm-usage'])
            result['version'] = browser.version
            try:
                smoke(browser)
            finally:
                browser.close()
        result['ok'] = True
    except Exception as exc:
        # Never record a bridge URL, token, browser logs or session data.
        result.update(ok=False, last_stage=stage, error=type(exc).__name__)
        print('FAIL', stage, type(exc).__name__)
    finally:
        result['passed'] = len(result['checks'])
        REPORT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return int(not result['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
