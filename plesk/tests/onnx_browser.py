"""Loopback HTTP -> browser -> ONNX model and DSL tests. No editor or CDN."""
import argparse, json, os
from playwright.sync_api import sync_playwright

def run(port):
    base=f'http://127.0.0.1:{port}/local/'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('PAGEVM_CHROMIUM'),chromium_sandbox=True)
        try:
            page=browser.new_page(service_workers='block')
            seen=[]
            page.on('request',lambda r:seen.append(r.url))
            page.route('**/*',lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
            # Static document with same host and server headers; no Office startup or requests.
            response=page.goto(base+'notices.txt')
            assert response.status==200
            result=page.evaluate("""async () => {
                if (!window.crossOriginIsolated) throw Error('COOP/COEP');
                const r=await import('./router.mjs');
                const rows=[['A',30],['B',4]];
                const query='Zapisz arkusz ODS, potem utwórz dokument PDF';
                const p=await r.plan(query,rows,'local');
                if(p.amountCents!==34||p.dsl.join(';')!=='CALC ODS;WRITER PDF') throw Error('Plan');
                await r.verifyPlan(p,query,rows,'local');
                let stale=false;
                try{await r.verifyPlan(p,query,[['Dostawa',34]],'local')}catch(e){stale=true}
                if(!stale)throw Error('Stale plan accepted');
                return {model:p.model,modelSHA256:p.modelSHA256,dsl:p.dsl,amountCents:p.amountCents,
                        planningMs:p.planningMs,initMs:p.initMs,changedRowsRejected:stale};
            }""")
            assert all(x.startswith(base) for x in seen)
            assert all(base+f in seen for f in ('route.onnx','route.json','ort-wasm-simd-threaded.wasm'))
            return dict(browser=browser.version,ok=True,scope='HTTP deployment, localhost only, ONNX planning and verification, no office',**result)
        finally:
            browser.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8080)
    print(json.dumps(run(parser.parse_args().port)))
