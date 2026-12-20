"""Real loopback kiosk: plan + accept + check archives, host without container."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import tempfile,subprocess,os,sys,socket,json,zipfile,hashlib,time
here=Path(__file__).resolve().parent
root=here.parents[2]
def main():
 with tempfile.TemporaryDirectory() as d,socket.socket() as sock:
    (Path(d)/'Downloads').mkdir()
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1];sock.close()
    env=dict(os.environ,HOME=d,PAGEVM_AUTO='1',PAGEVM_OFFICE='1',PAGEVM_HOME=d+'/Stan',PAGEVM_WEB_VISIBLE='0',PAGEVM_UNO_VISIBLE='0')
    proc=subprocess.Popen([sys.executable,'-B','light/server.py','--port',str(port),'--internal'],env=env,cwd=root)
    try:
      samples=[]
      with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM'),chromium_sandbox=True)
        page=browser.new_page(viewport={'width':1200,'height':756})
        errors=[]
        page.on('pageerror',lambda e: errors.append(type(e).__name__))
        page.goto(f'http://127.0.0.1:{port}/')
        page.click('#edit');page.fill('#csv','Nazwa;Kwota\nOlej;14,01\nSilnik;799,99')
        page.click('#accept')
        for prompt,expect in [('Podlicz kwoty','total'),('Zapisz arkusz ODS, potem utwórz dokument PDF','documents'),
         ('Sprawdź sumę przez OCR','audit'),('Przygotuj pełny raport','report')]:
            page.fill('#r-input',prompt)
            page.click('#r-plan')
            page.wait_for_function("() => document.querySelector('#dialog').open || document.querySelector('#r-status').dataset.kind==='failed'")
            if not page.is_visible('#r-run'):raise AssertionError(page.inner_text('#r-status'))
            assert len(list((Path(d)/'Downloads').glob('*.zip')))==len(samples)
            page.click('#r-run')
            page.wait_for_function("() => ['verified','failed'].includes(document.querySelector('#r-status').dataset.kind)",timeout=160000)
            assert page.locator('#r-status').get_attribute('data-kind')=='verified',page.inner_text('#r-status')
            result=json.loads(page.locator('[data-receipt]').get_attribute('data-receipt'))
            receipt=result['status']
            assert receipt['workflow']==expect and receipt['verified'] and receipt['amountCents']==81400
            with zipfile.ZipFile(Path(d)/'Downloads'/(receipt['job']+'.zip')) as z:
                rec=json.loads(z.read('result.json'))
                assert rec['dsl']==result['plan']['dsl']
                for file,meta in rec['files'].items():assert hashlib.sha256(z.read(file)).hexdigest()==meta['sha256']
                proof=dict(workflow=expect,command=prompt,finished=receipt['finished'],ms=receipt['ms'],dsl=rec['dsl'],
                    file_count=len(rec['files']),plan_ms=result['plan']['planningMs'],amountCents=rec['amountCents'])
                print(proof,flush=True);samples.append(proof)
        assert not errors,errors
        version=browser.version
        browser.close()
      (here/'desktop-host.json').write_text(json.dumps(dict(context='host loopback kiosk, no Docker',ok=True,browser=version,samples=samples),ensure_ascii=False,indent=2)+'\n')
    finally:
        proc.terminate();proc.wait(timeout=5)
if __name__=='__main__':main()
