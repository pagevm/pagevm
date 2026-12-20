"""PageVM Local. Install from PHP, restart the same isolated Chromium profile offline, run voice jobs through the UI.

From pagevm/ with Playwright, PHP CLI, Chromium and pdftotext installed:
    python3 -B light/bench/dev4/local_voice.py --out /tmp/voice.json
    python3 -B light/bench/dev4/local_voice.py --mic --out /tmp/voice-mic.json
Set PAGEVM_CHROMIUM to override Playwright's browser. --mic only uses a prerecorded
WAV through Chromium's fake capture device. No physical microphone is opened.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
import wave
from xml.etree import ElementTree as ET
import zipfile

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2] / 'plesk'
OFFICE = ['CALC ODS', 'WRITER PDF']
MIXED = ['WRITER DOCX', 'CALC XLSX']
SUM = ['TOTAL SHOW']
A = [('Obudowa', 16020), ('Sterownik', 23040), ('Zasilanie', 5940)]
B = [('Kabel', 775), ('Modem', 1)]


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def ms(since):
    return round(1000 * (time.perf_counter() - since), 2)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def prepare_mic(src, dst):
    """Leave a little silence so the first syllable survives device startup."""
    with wave.open(str(src), 'rb') as f, wave.open(str(dst), 'wb') as out:
        check(f.getsampwidth() == 2, 'The fixture must be signed PCM16')
        out.setparams(f.getparams())
        silence = bytes(f.getframerate() * f.getnchannels())
        out.writeframes(silence + f.readframes(f.getnframes()) + silence)
        return 1000 * f.getnframes() // f.getframerate() + 1300


def verify_files(page, out, rows, proof):
    """Compare the UI receipt to the downloaded log and check actual Office data."""
    with page.expect_download() as grab:
        page.locator('#r-files a[download$=".json"]').click()
    received = json.loads(grab.value.path().read_bytes())
    check(received == proof, 'Downloaded journal differs from the active result')
    checked = []
    for item in proof['completed']:
        check(item['verified'], item)
        if item['step'] == 'TOTAL SHOW':
            continue
        name = item['name']
        check(re.fullmatch(r'PageVM-(?:writer|calc)\.(?:ods|xlsx|pdf|odt|docx)', name), name)
        with page.expect_download() as grab:
            page.locator('#r-files a[download="' + name + '"]').click()
        path = out / name
        grab.value.save_as(path)
        doc = path.read_bytes()
        check(sha(doc) == item['sha256'] and len(doc) == item['bytes'], name)
        cents = proof['amountCents']
        total = f'{cents//100},{cents%100:02d}'
        if path.suffix == '.pdf':
            check(doc.startswith(b'%PDF-'), name)
            text = subprocess.check_output(['pdftotext', str(path), '-'], text=True, timeout=15)
            check(total in text.replace('.', ','), (name, text[:300]))
        else:
            with zipfile.ZipFile(path) as archive:
                check(archive.testzip() is None, name)
                docs = [ET.fromstring(archive.read(k)) for k in archive.namelist() if k.endswith('.xml')]
                text = ' '.join(''.join(d.itertext()) for d in docs)
                if name.endswith('.docx'):
                    check(total in text, (name, text[:300]))
                if name.endswith('.ods'):
                    # XML node prefixes vary with the installed build.
                    cells = [c for c in ET.fromstring(archive.read('content.xml')).iter() if c.tag.endswith('}table-cell')]
                    sums = [(c.get('{urn:oasis:names:tc:opendocument:xmlns:office:1.0}value'),v)
                            for c in cells for k,v in c.attrib.items() if k.endswith('}formula')]
                    check(any('SUM(' in formula and round(float(value)*100)==cents
                              for value,formula in sums if value), (name,sums))
                if name.endswith('.xlsx'):
                    sheet = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
                    check(any('SUM(' in (f.text or '') and round(float(v.text)*100)==cents
                              for c in sheet.findall('.//{*}c')
                              for f in c.findall('{*}f') for v in c.findall('{*}v')), name)
        check(all(label in text for label,_ in rows), (name,text[:300]))
        checked.append(name)
    check(len(checked) == len([s for s in proof['dsl'] if s != 'TOTAL SHOW']), checked)
    return checked


def ready(page, selector, timeout=160000):
    page.wait_for_selector(selector + ', #retry:not([hidden])', timeout=timeout)
    if page.is_visible('#retry'):
        raise RuntimeError(page.inner_text('#status'))


def run(args, data, tmp, pw):
    app = args.site.resolve() / 'httpdocs' / 'local'
    grammar = json.loads((app / 'grammar.json').read_text(encoding='utf-8'))
    model_hash = sha((app / 'route.onnx').read_bytes())
    fixture = app / 'demo-office.wav'
    flags = ['--disable-dev-shm-usage', '--disable-features=BackForwardCache',
             '--disable-background-networking']
    if args.mic:
        wav = tmp / 'microphone.wav'
        record_ms = prepare_mic(fixture, wav)
        flags += ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
                  '--use-file-for-fake-audio-capture=' + str(wav) + '%noloop']
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        host = '127.0.0.1:' + str(sock.getsockname()[1])
    url = 'http://' + host + '/local/'

    def trace(req):
        if req.url.startswith(('http:', 'https:')) and not req.url.startswith(url):
            data['external'].append(urlsplit(req.url).hostname)

    def browser(offline):
        ctx = pw.chromium.launch_persistent_context(
            str(tmp / 'profile'), viewport={'width': 1400, 'height': 900},
            executable_path=os.getenv('PAGEVM_CHROMIUM'), chromium_sandbox=True,
            offline=offline, accept_downloads=True, args=flags)
        ctx.on('request', trace)
        ctx.on('requestfailed',lambda r:print('Request failed',r.url[:100],r.failure,flush=True))
        ctx.on('response',lambda r:print('Response',r.url[:100],r.status,flush=True) if r.status!=200 else None)
        ctx.on('console',lambda m:print(m.type,m.text[:200],flush=True) if m.type=='error' and 'QObject' not in m.text else None)
        ctx.on('page', lambda p: p.on('pageerror', lambda e: data['errors'].append(str(e)[:250])))
        if offline and args.mic:
            ctx.grant_permissions(['microphone'], origin='http://' + host)
        return ctx

    server = subprocess.Popen(['php','-n','-S',host,'-t','httpdocs','bin/router.php'],
                              cwd=args.site, stderr=subprocess.DEVNULL)
    try:
        with browser(False) as ctx:
            data['browser'] = ctx.browser.version
            check(server.poll() is None, 'PHP listener failed')
            origin = ctx.new_page()
            t = time.perf_counter()
            origin.goto(url)
            ready(origin, '#local:not([hidden])', 90000)
            origin.click('#local')
            ready(origin, 'body[data-ready=writer]')
            data['install_writer_ms'] = ms(t)
            print('Writer installed', data['install_writer_ms'], flush=True)
            server.terminate()
            server.wait(5)
            data['php_stopped'] = True
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(5)

    with browser(True) as ctx:
        page = ctx.new_page()
        page.set_default_timeout(120000)

        def open_offline():
            started = time.perf_counter()
            r = page.goto(url) if page.url == 'about:blank' else page.reload()
            check(r.from_service_worker, 'Navigation did not come from the Service Worker')
            check(page.evaluate('crossOriginIsolated && !navigator.onLine'), 'Offline or isolation missing')
            ready(page, 'body[data-ready=writer]')
            return ms(started)

        data['writer_ms'] = open_offline()
        data['offline'] = data['via_service_worker'] = True
        print('Restarted offline', data['writer_ms'], flush=True)
        page.wait_for_timeout(1450)
        page.keyboard.type('Keep my draft 7291')
        page.keyboard.press('Enter')
        page.click('#r-toggle')

        def grant(files, voice, count):
            page.click('#auto-open')
            page.locator('#auto-files').set_checked(files)
            page.locator('#auto-voice').set_checked(voice)
            page.fill('#auto-limit', str(count))
            page.fill('#auto-max', '500')
            page.fill('#auto-rows', '3')
            page.click('#auto-grant')
            page.locator('#auto-stop').wait_for(state='visible', timeout=8000)

        def revoke():
            page.click('#auto-stop')
            page.locator('#auto-stop').wait_for(state='hidden', timeout=8000)

        def enter(rows, cmd='Podlicz kwoty'):
            csv = '\n'.join(f'{name};{n//100},{n%100:02d}' for name,n in rows)
            page.fill('#r-csv', 'Pozycja;Kwota\n' + csv)
            page.fill('#r-input', cmd)

        ids = set()
        receipt = lambda: page.locator('#assistant').get_attribute('data-receipt')

        def job(name, rows, *, cmd=None, demo=None, upload=None, mic=False, dsl=None, remaining=None):
            enter(rows, cmd or 'Podlicz kwoty')
            before = receipt()
            page.evaluate("""() => {
                const state = document.querySelector('#r-status');
                window.observedStatus = [];
                window.stateObserver = new MutationObserver(() => observedStatus.push(state.dataset.kind));
                stateObserver.observe(state, {attributes:true, childList:true});
            }""")
            started = time.perf_counter()
            if demo:
                page.click('#auto-demo-' + demo)
            elif upload:
                page.set_input_files('#auto-wav', str(upload))
            elif mic:
                page.click('#auto-mic')
                page.wait_for_selector('#r-status[data-kind=recording], #r-status[data-kind=failed]',timeout=12000)
                check(page.locator('#r-status').get_attribute('data-kind') == 'recording',
                      page.inner_text('#r-status'))
                page.wait_for_timeout(record_ms)
                page.click('#auto-mic')
            else:
                page.click('#r-plan')
            page.wait_for_function("""() => observedStatus.some(k=>['verified','failed','planned'].includes(k))
              && ['verified','failed','planned'].includes(document.querySelector('#r-status').dataset.kind)""")
            elapsed = ms(started)
            status = page.locator('#r-status')
            kind = status.get_attribute('data-kind')
            msg = status.inner_text()
            print('Observed',name,msg,flush=True)
            states = page.evaluate('() => {stateObserver.disconnect(); return observedStatus}')
            print(name, kind, elapsed, msg, flush=True)
            check('planned' not in states and not page.is_visible('#r-run'), (name, 'Unexpected plan preview', states))
            if dsl is None:
                check(kind == 'failed' and receipt() == before, (name,msg,states))
                data['refusals'].append(dict(test=name, message=msg, ui_ms=elapsed))
                return
            check(kind == 'verified' and before != receipt(), (name,msg,states))
            proof = json.loads(receipt())
            auto = proof['autonomy']
            source = 'voice' if demo or upload or mic else 'text'
            check(auto['source'] == source and auto['remaining'] == remaining, (name,auto))
            check('grantId' not in auto and auto['policy']['maxCents'] == 50000, 'Invalid policy or exposed grant ID')
            req = auto['requestId']
            check(req and req not in ids, 'Missing or repeated request ID')
            ids.add(req)
            if source == 'voice':
                speech = auto['speech']
                check(speech['backend'] and speech['ms'] >= 0, speech)
                check(grammar['phrases'].get(speech['transcript']) == speech['command'], speech)
                if 'dsl' in grammar:
                    check(grammar['dsl'][speech['transcript']] == dsl, speech)
            check(proof['engine']=='local' and proof['verified'] and proof['dsl']==dsl, proof)
            check(proof['modelSHA256']==model_hash, 'Unexpected ONNX model')
            check([item['step'] for item in proof['completed']] == dsl, 'Missing or extra step')
            check(proof['count']==len(rows) and proof['amountCents']==sum(c for _,c in rows), proof)
            check(proof['rowsSHA256']==sha(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()), proof)
            files = verify_files(page, tmp, rows, proof)
            data['samples'].append(dict(test=name, ui_ms=elapsed, proof=proof, checked_files=files))

        grant(False, False, 2)
        job('outside_file_scope', A, cmd='Podlicz kwoty, potem utwórz dokument PDF')
        revoke()
        grant(True, True, 4 + int(args.mic))
        job('demo_office', A, demo='office', dsl=OFFICE, remaining=3+int(args.mic))
        job('over_max_rows', [('A',1),('B',1),('C',1),('D',1)])
        job('over_max_amount', [('A',50001)])
        job('denied_voice', A, demo='deny')
        job('demo_mixed', B, demo='mixed', dsl=MIXED, remaining=2+int(args.mic))
        job('wav_upload', [('Kable',1748),('Rama',3263)], upload=fixture, dsl=OFFICE, remaining=1+int(args.mic))
        if args.mic:
            job('fake_mic', A, mic=True, dsl=OFFICE, remaining=1)
        job('typed_total', [('Wtyk',50000)], dsl=SUM, remaining=0)
        job('over_max_runs', B)
        revoke()

        page.click('#auto-history summary')
        with page.expect_download() as grab:
            page.click('#auto-export')
        journal = json.loads(grab.value.path().read_bytes())
        successes = [row['requestId'] for row in journal if row['event']=='Zweryfikowano']
        rejected = [row for row in journal if row['event']=='Zatrzymano']
        check(len(rejected) == len(data['refusals']), 'Unexpected rejection count in journal')
        check(len(successes) == len(ids) and set(successes) == ids, 'Unexpected request IDs in journal')
        check('grantId' not in json.dumps(journal), 'Session grant ID in journal')
        data['journal_checked'] = True

        def manual():
            enter(B)
            page.click('#r-plan')
            page.locator('#r-run').wait_for(state='visible', timeout=8000)
            check(page.locator('#r-status').get_attribute('data-kind') == 'planned', 'Manual review missing')

        manual()
        data['manual_after_revoke'] = True
        page.click('#r-close')
        page.locator('#format').select_option('odt')
        with page.expect_download() as pending:
            page.click('#save')
        with zipfile.ZipFile(pending.value.path()) as z:
            check('Keep my draft 7291' in z.read('content.xml').decode(), 'Active Writer draft changed')
        data['unsaved_draft_preserved'] = True
        page.click('#r-toggle')
        grant(True, True, 1)
        page.on('dialog', lambda d: d.accept() if d.type == 'beforeunload' else d.dismiss())
        data['reload_ms'] = open_offline()
        page.click('#r-toggle')
        manual()
        data['manual_after_reload'] = True
        check(not data['external'] and not data['errors'], (data['external'],data['errors']))
        data['ok'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=SITE, help='Directory containing httpdocs/ and bin/router.php')
    parser.add_argument('--out', type=Path, default=HERE/'local-voice.json')
    parser.add_argument('--mic', action='store_true', help='Also feed the office WAV to a simulated Chromium input device')
    args = parser.parse_args()
    data = dict(mode='Local, persistent profile, PHP stopped, Chromium restarted offline',
                simulated_mic=args.mic, samples=[], refusals=[], external=[], errors=[], ok=False)
    try:
        with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
            run(args, data, Path(work), pw)
    except Exception as exc:
        data['failure'] = (type(exc).__name__ + ': ' + str(exc))[:500]
        raise
    finally:
        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
