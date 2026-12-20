#!/usr/bin/env python3
"""Real UNO exports, offline Writer and Calc in a shared engine after closing HTTP listener."""
import argparse, json, os, platform, tempfile, threading
from pathlib import Path
from time import monotonic
from xml.etree import ElementTree
from zipfile import ZipFile
from playwright.sync_api import sync_playwright
from serve import ROOT, create, MANIFEST


def copy(page,target,marker):
    ext=target.suffix[1:]
    page.locator('#format').select_option(ext)
    with page.expect_download(timeout=40000) as event:page.click('#save')
    event.value.save_as(target)
    if ext=='pdf':
        assert target.read_bytes().startswith(b'%PDF-')
    else:
        with ZipFile(target) as z:
            xml=''.join(''.join(ElementTree.fromstring(z.read(k)).itertext()) for k in z.namelist() if k.endswith('.xml'))
            assert marker in xml,(ext,xml[:80])
    return target.stat().st_size


def exercise(browser,base,srv,cdn,separate_tabs):
    context=browser.new_context(viewport={'width':1366,'height':768})
    outside=[];errors=[]
    report={'browser':browser.version,'os':platform.system()+' '+platform.machine(),
            'size_bytes':sum(x['bytes'] for x in MANIFEST),'mirror':not cdn,'phases':[]}
    def new_page():
        page=context.new_page()
        page.on('pageerror',lambda e: errors.append(type(e).__name__))
        page.on('dialog',lambda msg: msg.accept())
        page.on('request',lambda r:outside.append(r.url) if r.url.startswith(('http:','https:')) and not r.url.startswith(base) else None)
        page.set_default_timeout(60000)
        return page
    page=new_page()
    try:
        with tempfile.TemporaryDirectory() as work:
            dest=Path(work)
            order=['writer','calc','writer'] if separate_tabs else ['cache','writer','calc']
            for i,kind in enumerate(order):
                if i==1 or (i==2 and separate_tabs):
                    page.close()
                    page=new_page()
                    page.wait_for_timeout(2000)
                    if i==1:
                        srv.shutdown();srv.server_close();context.set_offline(True)
                start=monotonic()
                switch=i==2 and not separate_tabs
                if switch:
                    page.click('#newCalc')
                else:
                    response=page.goto(base+{'writer':'','calc':'?new=calc','cache':'?prepare=1'}[kind])
                if not i:page.click('#install' if cdn else '#local')
                page.wait_for_function('kind=>document.body.dataset.ready===kind || !document.querySelector("#retry").hidden',arg=kind,timeout=200000)
                assert page.get_attribute('body','data-ready')==kind,page.inner_text('#status')
                assert page.evaluate('crossOriginIsolated')
                assert not i or (response.from_service_worker and not page.evaluate('navigator.onLine'))
                phase={'app':kind,'server_stopped':bool(i),'offline':bool(i),
                       'from_service_worker':response.from_service_worker,'same_engine_switch':switch,
                       'ready_seconds':round(monotonic()-start,3)}
                print('ready',phase,flush=True)
                if i:
                    native,alt=('odt','docx') if kind=='writer' else ('ods','xlsx')
                    page.wait_for_timeout(1200)
                    page.keyboard.type('PageVM 4426')
                    page.keyboard.press('Enter')
                    page.wait_for_timeout(450)
                    outputs={}
                    for fmt in [native,alt,'pdf']:
                        outputs[fmt]=copy(page,dest/('test.'+fmt),'PageVM 4426')
                    page.set_input_files('#input',dest/('test.'+alt))
                    page.wait_for_function('name=>document.querySelector("#name").textContent===name',arg='test.'+alt)
                    page.wait_for_timeout(900)
                    page.keyboard.type('Again 7842')
                    page.keyboard.press('Enter')
                    page.wait_for_timeout(400)
                    outputs['reopened_'+alt]=copy(page,dest/('reopen.'+alt),'Again 7842')
                    phase['bytes']=outputs
                report['phases'].append(phase)
            assert not errors,errors
            assert sorted(outside)==(sorted(x['url'] for x in MANIFEST) if cdn else []),outside
            report.update(page_errors=errors,external_requests=outside,ok=True)
            return report
    finally:
        context.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vendor',type=Path,default=ROOT/'vendor')
    parser.add_argument('--cdn',action='store_true')
    parser.add_argument('--separate-tabs',action='store_true',help='Start Writer online, then Calc and Writer in fresh offline tabs.')
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if not args.cdn and not all((args.vendor/x['name']).is_file() for x in MANIFEST):
        parser.error('Użyj --vendor KATALOG lub jawnej opcji --cdn')
    srv=create(0,args.vendor)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            proxy=os.getenv('HTTPS_PROXY') if args.cdn else None
            b=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM'),
                proxy={'server':proxy,'bypass':'127.0.0.1'} if proxy else None,
                args=['--disable-dev-shm-usage','--disable-background-networking','--disable-features=BackForwardCache','--disk-cache-size=8388608'])
            try:result=exercise(b,'http://127.0.0.1:'+str(srv.server_port)+'/local/',srv,args.cdn,args.separate_tabs)
            finally:b.close()
    finally:srv.shutdown();srv.server_close()
    contents=json.dumps(result,indent=2)+'\n'
    if args.out:args.out.write_text(contents,encoding='utf-8')
    print(contents)

if __name__=='__main__':main()
