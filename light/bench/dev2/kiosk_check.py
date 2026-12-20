"""Verify the approve button, loopback API, real runner and file handoff on a prepared Linux host."""
import os, subprocess, sys, tempfile, socket, json
from pathlib import Path
from playwright.sync_api import sync_playwright
from compose_bench import ROOT,check

def main():
    with tempfile.TemporaryDirectory() as td, socket.socket() as sock:
        base=Path(td)
        (base/'Downloads').mkdir()
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        sock.close()
        env=dict(os.environ,HOME=td,PAGEVM_AUTO='1',PAGEVM_OFFICE='1',PAGEVM_HOME=str(base/'Stan'),
                 PAGEVM_UNO_VISIBLE='0',PAGEVM_WEB_VISIBLE='0')
        entry=str(ROOT/'light/server.py')
        p=subprocess.Popen([sys.executable,'-u','-B',entry,'--port',str(port),'--internal'],
            env=env,cwd=ROOT,stdout=subprocess.DEVNULL)
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get('PAGEVM_CHROMIUM'),chromium_sandbox=True)
                page=browser.new_page(viewport=dict(width=1200,height=756))
                errors=[]
                page.on('pageerror',lambda e: errors.append(type(e).__name__))
                page.goto(f'http://127.0.0.1:{port}/')
                page.click('#edit')
                page.fill('#csv',(ROOT/'light/examples/projekt.csv').read_text(encoding='utf-8'))
                page.click('#accept')
                page.wait_for_selector('#dialog',state='hidden')
                page.click('#job')
                assert page.is_checked('#audioGate') and not list((base/'Downloads').glob('*.zip'))
                with page.expect_response('**/task/start') as response:
                    page.click('#startJob')
                assert response.value.status==202
                page.wait_for_function("() => document.querySelector('#phase').innerText.startsWith('Wynik') || document.querySelector('#phase').innerText.startsWith('Zatrzymano')",timeout=170000)
                phase=page.inner_text('#phase')
                assert '450' in phase and not errors,(phase,errors)
                path,=(base/'Downloads').glob('*.zip')
                data=check(path,'report')
                assert data['source']=='kiosk' and data['job'] in page.inner_text('#jobInfo')
                print(json.dumps(dict(ok=True,browser=browser.version,method='Local internal PageVM HTTP UI, Playwright clicks, full task, temporary home. No Docker or RFB. Archive verified.',source=data['source'],steps=data['finished'],ms=data['ms'],amountCents=data['amountCents'],pageErrors=errors),indent=2))
                browser.close()
        finally:
            p.terminate()
            p.wait(timeout=10)

if __name__=='__main__':main()
