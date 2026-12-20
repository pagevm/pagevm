"""Benchmark offline. Requires Playwright in the test environment exclusively."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import math, json, statistics, os, platform, hashlib
OUT=Path(__file__).resolve().parent
HTML=OUT.parents[1]/'PageVM.html'
PHRASE='Otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik.'
def stats(times):
    return {'samples_ms':times,'median_ms':round(statistics.median(times),2),
            'p95_nearest_rank_ms':round(sorted(times)[math.ceil(.95*len(times))-1],2)}

def run():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM') or None,
          args=['--disable-gpu','--disable-background-networking','--disable-dev-shm-usage'])
        context=browser.new_context(viewport={'width':1360,'height':920},locale='pl-PL',offline=True)
        page=context.new_page()
        err=[]; traffic=[]
        page.on('pageerror',lambda e:err.append(type(e).__name__))
        page.on('request',lambda r:traffic.append(r.resource_type) if not r.url.startswith(('file:','data:','blob:')) else None)
        page.set_default_timeout(30000)
        ready=[];demo=[];paint=[]
        for i in range(12):
            page.goto(HTML.as_uri(),wait_until='load')
            page.wait_for_selector('body[data-ready=true]')
            if i==1:page.screenshot(path=OUT/'pracownia.png',full_page=True)
            data=page.evaluate("""async cmd=>{
              await new Promise(requestAnimationFrame);
              const start=performance.now();
              const r=await PageVM.run(cmd);
              const end=performance.now();
              await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
              return [pagevmReadyMs,end-start,performance.now()-start,r.steps,r.active,r.amountCents,
                  document.querySelectorAll('#reportGraph > div').length];
            }""",PHRASE)
            assert data[3:]==[['open','sum','plot','note','speak'],'notes',140000,5], data
            if i:
                for a,d in zip([ready,demo,paint],data[:3]):a.append(round(d,3))
            page.evaluate("localStorage.clear()")
        assert not traffic and not err,(traffic,err)
        data={'version':browser.version,'os':platform.system()+' '+platform.machine(),
          'method':'file://, offline, headless, Chromium already open. One warm-up excluded. Same page reloaded with cleared localStorage. Times within the renderer. 2x rAF is a frame proxy only. No audio.',
          'bytes':HTML.stat().st_size,'sha256':hashlib.sha256(HTML.read_bytes()).hexdigest(),
          'app_ready':stats(ready),'demo_dom':stats(demo),'demo_two_frames':stats(paint),
          'network_requests':len(traffic),'page_errors':err}
        page.close()
        # Separate synthetic API test. No physical microphone and no synthesized wave.
        p=context.new_page()
        p.add_init_script("""window.SpeechRecognition=class {
           processLocally=false;
           start(){ window.localChoice=this.processLocally;
             setTimeout(()=>{this.onresult({results:[[{transcript:'uruchom raport'}]]});this.onend()},40) }
        };
        Object.defineProperty(window,'speechSynthesis',{value:{
          getVoices(){return [{lang:'pl-PL',localService:true}]},
          speak(u){window.lastSpeech=u.text},cancel(){}
        }});
        window.SpeechSynthesisUtterance=class {constructor(s){this.text=s}};""")
        p.goto(HTML.as_uri())
        p.click('#voice');p.click('#mic');p.click('#localSpeech')
        p.wait_for_function("document.querySelector('#text').value==='uruchom raport'")
        assert p.evaluate("window.localChoice && !window.lastSpeech && !document.querySelector('#summary')")
        p.press('#text','Enter')
        p.wait_for_function("window.lastSpeech && window.lastSpeech.includes('1400') || window.lastSpeech?.replace(/\\s/g,'').includes('1400')")
        assert p.inner_text('#summary')==p.evaluate('window.lastSpeech')
        data['stubbed_voice']={'localChoice':True,'confirmation':True,'summaryMatches':True,'real_audio':False}
        browser.close()
        return data
if __name__=='__main__':
    data=run()
    (OUT/'browser.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print({k:d.get('median_ms') if k.endswith(('ready','dom','frames')) else d for k,d in data.items() if k!='method'})

