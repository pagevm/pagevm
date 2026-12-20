"""ONNX and policy checks without installing Office. No live desktop or audio required."""
import json,sys,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[2]/'local'))
from serve import create
def run():
  srv=create(0)
  thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
  try:
    with sync_playwright() as pw:
      browser=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM'),chromium_sandbox=True)
      page=browser.new_page()
      page.goto(f'http://127.0.0.1:{srv.server_port}/local/notices.txt')
      result=page.evaluate("""async()=>{
        const {createSession,buildGrant}=await import('./autonomy.mjs');
        const ok=[],deny=[];
        let starts=0,wall=1000,monotonic=50;
        const s=createSession('local',null,()=>wall,()=>monotonic);
        let rows=[['A',12],['B',3]];
        const defaults={maxRows:2,maxCents:15,maxRuns:2,ttlSec:10,voice:false,files:false};
        const run=(text='Podlicz kwoty',opts={})=>s.run({text,read:()=>rows,notify:()=>{},execute:async input=>{starts++;return input.meta.remaining},...opts});
        const reject=async(name,f)=>{
          const before=starts;
          try{await f()}catch(e){
            if(starts!==before)throw Error('Side effect before refusal: '+name);
            deny.push([name,e.message]);return;
          }
          throw Error('Not rejected: '+name);
        };
        const accept=async(name,left,f)=>{
          const before=starts;
          if(await f()!==left || starts!==before+1)throw Error('Bad job: '+name);
          ok.push(name)
        };
        await reject('no grant',()=>run());
        await reject('limit too high',()=>s.allow({...defaults,maxRuns:100}));
        await s.allow(defaults);
        await reject('implicit extra step',()=>run('Podlicz kwoty, potem utwórz dokument PDF'));
        await reject('no microphone access',()=>run('',{blob:new Blob(['hi']),decode:()=>{starts++;throw Error()}}));
        await reject('unsupported action',()=>run('Wyślij dokument PDF do księgowej'));
        await reject('too many actions',()=>run('Podlicz kwoty;Podlicz kwoty'));
        await reject('wrong engine',()=>run('Sprawdź sumę przez OCR'));
        await reject('invalid amount',()=>run(undefined,{read:()=>[['A',-1]]}));
        await reject('formula as label',()=>run(undefined,{read:()=>[['=A1',9]]}));
        await reject('over amount',()=>run(undefined,{read:()=>[['A',16]]}));
        await reject('over rows',()=>run(undefined,{read:()=>[...rows,['C',0]]}));
        let reads=0;
        await reject('mutate rows same total',()=>run(undefined,{read:()=>reads++?[['B',12],['A',3]]:rows}));
        await accept('inclusive amount and count',1,()=>run());
        const slow=run();
        await reject('concurrent call',()=>run());
        if(await slow!==0)throw Error('quota');
        ok.push('serialized');
        await reject('exhausted',()=>run());
        await s.revoke();
        await reject('after revoke',()=>run());
        await s.allow(defaults);
        wall+=10000;
        await reject('wall clock expiration',()=>run());
        await s.revoke();await s.allow(defaults);wall-=100000;monotonic+=10001;
        await reject('monotonic expiration',()=>run());
        await s.revoke();await s.allow({...defaults,voice:true});
        await reject('voice/plan mismatch',()=>run('',{blob:new Blob(['hi']),decode:async()=>({command:'Podlicz kwoty',transcript:'test',dsl:['CALC ODS']})}));
        await reject('revoked during recognition',()=>run('',{blob:new Blob(['hi']),decode:async()=>{
          await s.revoke();return {command:'Podlicz kwoty',transcript:'test',dsl:['TOTAL SHOW']};
        }}));
        await s.allow({...defaults,files:true});
        await accept('multiple steps one slot',1,()=>run('Zapisz arkusz ODS, potem utwórz dokument PDF'));
        return {ok,deny,starts};
      }""")
      result.update(browser=browser.version,scope='real ONNX + client policy, executor counter, synthetic recognizer responses')
      print(json.dumps(result,ensure_ascii=False,indent=2))
      browser.close()
  finally:
    srv.shutdown();srv.server_close()
if __name__=='__main__':run()
