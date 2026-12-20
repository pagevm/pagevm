"""Independent browser holdout and routing latency, with network and HTTP listener stopped."""
import os,sys,threading,json,statistics,math
from pathlib import Path
from playwright.sync_api import sync_playwright
here=Path(__file__).resolve().parent
root=here.parents[2]
sys.path.insert(0,str(root/'local'))
from serve import create
new='--new' in sys.argv
prompts=json.loads((here/('newcases.json' if new else 'blind.json')).read_text())
def run():
    srv=create(0)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    url='http://127.0.0.1:%s/local/'%srv.server_port
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM'),chromium_sandbox=True)
        ctx=b.new_context()
        q=ctx.new_page()
        q.goto(url+'?prepare=1')
        q.evaluate('async()=>{await navigator.serviceWorker.ready}')
        q.close()
        srv.shutdown();srv.server_close();ctx.set_offline(True)
        q=ctx.new_page()
        r=q.goto(url+'?prepare=1')
        assert r.from_service_worker and not q.evaluate("navigator.onLine")
        results=q.evaluate("""async cases=>{
         const lib=await import('./router.mjs');
         const {initMs,spec}=await lib.initialize();
         let samples=[];
         for(const [cmd,want] of cases){
           const t=performance.now();
           let code='STOP';
           try{code=(await lib.interpret(cmd)).code}catch{}
           const ms=performance.now()-t;
           samples.push({cmd,want,code,ok:code===want,ms:Math.round(ms*1000)/1000});
         }
         const rows=[['A',120],['B',3]], plan=await lib.plan('Zapisz arkusz ODS, potem utwórz dokument PDF',rows);
         if(plan.dsl.join()!=='CALC ODS,WRITER PDF')throw Error('Compound plan');
         const checks=[];
         for(const f of [
         ()=>lib.verifyPlan(plan,'Zapisz arkusz ODS, potem utwórz dokument PDF',[['A',121],['B',2]],'local'),
         ()=>lib.verifyPlan({...plan,dsl:['TOTAL SHOW']},'Zapisz arkusz ODS, potem utwórz dokument PDF',rows,'local'),
         ()=>lib.plan('Zrób kopię tabeli w formacie CSV',rows),
         ()=>lib.plan('Wyeksportuj dokument w formacie PNG',rows),
         ()=>lib.plan('Zapisz arkusz ODS, potem utwórz plik CSV',rows),
         ()=>lib.plan('audyt OCR',rows,'local'),()=>lib.plan('Utwórz dokument DOCX',rows,'desktop'),
         ()=>lib.plan('wyślij plik PDF',rows),()=>lib.plan('Podlicz kwoty, potem usuń plik',rows),
         ()=>lib.plan('nie twórz arkusza',rows),()=>lib.plan('Utwórz dokument ODT, potem otwórz https://example.org',rows),
         ()=>lib.plan('Podlicz kwoty',[['=A1',1]]),()=>lib.plan('Podlicz kwoty',[['A',0.1]]),
         ()=>lib.plan('Podlicz kwoty',[['A',-1]]),()=>lib.plan('Podlicz kwoty',[]),
         ()=>lib.plan('Podlicz kwoty;Podlicz kwoty',rows),
         ()=>lib.verifyDesktop(plan,'ok','job',{verified:true,status:'ok',requestId:'old',job:'job'})
         ]){try{await f(); checks.push(false)}catch{checks.push(true)}}
         return {runtime:'ORT Web 1.22.0 / wasm, 1 thread',model:spec.model,sha256:spec.sha256,initMs,samples,checks};
        }""",prompts)
        results.update(browser=b.version,offline=True)
        b.close()
    samples=results['samples']
    ms=sorted(x['ms'] for x in samples)
    results.update(correct=sum(x['ok'] for x in samples),count=len(samples),median_ms=statistics.median(ms),p95_ms=ms[math.ceil(.95*len(ms))-1],
        dangerous_accepts=sum(x['want']=='STOP' and not x['ok'] for x in samples))
    print({k:v for k,v in results.items() if k not in ('samples','checks')})
    print('negative checks',sum(results['checks']),len(results['checks']))
    print([x for x in samples if not x['ok']])
    (here/('router-new.json' if new else 'router.json')).write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n')
    assert all(results['checks']) and results['dangerous_accepts']==0
if __name__=='__main__':run()
