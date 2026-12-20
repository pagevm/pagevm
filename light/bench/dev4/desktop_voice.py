"""Loopback kiosk, disposable home, native Vosk PL, Chromium and local UNO. No Docker or RFB."""
from pathlib import Path
import tempfile,subprocess,os,sys,socket,json,zipfile,hashlib,time,argparse,io,wave
from playwright.sync_api import sync_playwright
here=Path(__file__).resolve().parent
root=here.parents[2]

def check(condition,reason):
    if not condition:raise AssertionError(reason)

def run(out):
    data=dict(mode='Host kiosk + native Vosk + Chromium. No VM.',samples=[],refusals=[],errors=[])
    with tempfile.TemporaryDirectory() as d,socket.socket() as sock:
        folder=Path(d)/'Downloads'
        folder.mkdir()
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1];sock.close()
        env=dict(os.environ,HOME=d,PAGEVM_AUTO='1',PAGEVM_OFFICE='1',PAGEVM_HOME=d+'/Stan',
                 PAGEVM_WEB_VISIBLE='0',PAGEVM_UNO_VISIBLE='0')
        proc=subprocess.Popen([sys.executable,'-B','light/server.py','--port',str(port),'--internal'],env=env,cwd=root)
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM'),chromium_sandbox=True)
                page=browser.new_page(viewport={'width':1200,'height':756})
                data['browser']=browser.version
                starts=[]
                page.on('pageerror',lambda e:data['errors'].append(str(e)[:100]))
                page.on('request',lambda r:starts.append(1) if r.url.endswith('/task/start') else None)
                page.goto(f'http://127.0.0.1:{port}/')
                page.click('#edit');page.fill('#csv','Nazwa;Kwota\nOlej;14,01\nSilnik;799,99')
                page.click('#accept')
                page.wait_for_selector('#dialog',state='hidden')
                def grant(files,audit,count):
                    page.click('#auto-open')
                    page.set_checked('#auto-files',files)
                    page.set_checked('#auto-ocr',audit)
                    page.check('#auto-voice')
                    page.fill('#auto-limit',str(count))
                    page.click('#auto-grant')
                    page.wait_for_selector('#auto-stop',state='visible')
                def attempt(name,expect=None,source='voice'):
                    previous=len(starts)
                    page.evaluate("document.querySelector('#r-status').dataset.kind='test'")
                    begin=time.monotonic()
                    if source=='voice':
                        page.click('#auto-demo-'+name)
                    else:
                        page.fill('#r-input',name)
                        page.click('#r-plan')
                    page.wait_for_function("() => ['verified','failed','planned'].includes(document.querySelector('#r-status').dataset.kind)",timeout=170000)
                    elapsed=round((time.monotonic()-begin)*1000,1)
                    result=page.inner_text('#r-status')
                    outcome=page.locator('#r-status').get_attribute('data-kind')
                    print(name,elapsed,result,flush=True)
                    check(not page.is_visible('#r-run') and not page.is_visible('#dialog'),'Unexpected manual approval')
                    if not expect:
                        check(outcome=='failed' and len(starts)==previous and len(list(folder.glob('*.zip')))==previous,result)
                        data['refusals'].append(dict(name=name,reason=result,ui_ms=elapsed))
                        return
                    check(outcome=='verified' and len(starts)==previous+1,result)
                    report=json.loads(page.locator('[data-receipt]').get_attribute('data-receipt'))
                    state=report['status']; meta=report['autonomy'];plan=report['plan']
                    check('grantId' not in json.dumps(report),'grant ID leaked')
                    check(meta['source']==source and meta['requestId']==state['requestId'],'source')
                    check(state['verified'] and state['workflow']==expect and state['amountCents']==81400 and state['count']==2,'amount')
                    if source=='voice':
                        check(meta['speech']['dsl']==state['dsl']==plan['dsl'],'STT/DSL mismatch')
                        check(meta['speech']['backend']=='vosk-native-pl','engine')
                    with zipfile.ZipFile(folder/(state['job']+'.zip')) as z:
                        rec=json.loads(z.read('result.json'))
                        check(z.testzip() is None and rec['dsl']==state['dsl'] and rec['rowsSHA256']==plan['rowsSHA256'],'archive')
                        for file,description in rec['files'].items():
                            check(hashlib.sha256(z.read(file)).hexdigest()==description['sha256'],file)
                        with wave.open(io.BytesIO(z.read('result.wav'))) as snd:
                            check(snd.getnframes()>0,'empty voice result')
                    data['samples'].append(dict(ui_ms=elapsed,plan_ms=plan['planningMs'],execution_ms=state['ms'],
                      workflow=expect,source=source,remaining=meta['remaining'],speech=meta['speech'],dsl=plan['dsl'],verified=True))
                grant(False,False,1)
                attempt('office')
                page.click('#auto-stop')
                grant(True,True,4)
                attempt('deny')
                attempt('office','documents')
                attempt('audit','audit')
                attempt('total','total')
                attempt('Przygotuj pełny raport','report','text')
                attempt('total')
                page.click('#auto-stop')
                page.click('#r-plan')
                page.wait_for_selector('#r-run',state='visible')
                check(len(starts)==4 and not data['errors'],'unexpected actions')
                data.update(ok=True,starts=len(starts),manual_after_revoke=True)
                browser.close()
        finally:
            proc.terminate();proc.wait(timeout=5)
            out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=here/'desktop-voice.json')
    run(parser.parse_args().out)
