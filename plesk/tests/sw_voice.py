"""SW installation, failure on tampering, offline fetch from a blob worker. No microphone."""
import json, os, shutil, socket, subprocess, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
ASSETS=['vendor/vosk.js','vendor/pl-0.22.tar.gz','demo-office.wav','demo-audit.wav',
        'demo-total.wav','demo-mixed.wav','demo-deny.wav','speech.mjs','grammar.json',
        'session.mjs','autonomy.mjs']
SETUP="""async () => {
    const sw=navigator.serviceWorker;
    const failure=new Promise(resolve=>{
      sw.addEventListener('message',e=>{
        if(e.data?.type==='pagevm.install-failed')resolve('refused');
      });
    });
    try {
      await sw.register('./sw.js',{scope:'./',updateViaCache:'none'});
    } catch(e) { /* detailed refusal must also reach the client */ }
    const ok=sw.ready.then(()=> 'ready');
    const timeout=new Promise(resolve=>setTimeout(()=>resolve('timeout'),45000));
    return Promise.race([ok,failure,timeout]);
}"""
READ="""async urls => {
    const code='onmessage=async e=>{try{const sizes=[];for(const url of e.data){'+
        'const r=await fetch(url);if(!r.ok)throw Error(r.status);sizes.push((await r.arrayBuffer()).byteLength);'+
        '}postMessage(sizes)}catch(err){postMessage(err.message)}}';
    const obj=URL.createObjectURL(new Blob([code],{type:'text/javascript'}));
    const w=new Worker(obj);
    try {
      return await new Promise((resolve,reject)=>{
        const id=setTimeout(()=>reject(Error('worker timeout')),45000);
        w.onmessage=e=>{clearTimeout(id);resolve(e.data)};
        w.onerror=()=>{clearTimeout(id);reject(Error('worker failed'))};
        w.postMessage(urls);
      });
    } finally {w.terminate(); URL.revokeObjectURL(obj)}
}"""

def run():
    with tempfile.TemporaryDirectory() as td, sync_playwright() as pw:
        directory=Path(td)
        site=directory/'httpdocs/local'
        shutil.copytree(ROOT/'httpdocs',directory/'httpdocs',ignore=shutil.ignore_patterns('vendor'))
        (site/'vendor').mkdir()
        for filename in ['vendor/vosk.js','vendor/pl-0.22.tar.gz']:
            shutil.copyfile(ROOT/'httpdocs/local'/filename,site/filename)
        (directory/'bin').mkdir()
        shutil.copyfile(ROOT/'bin/router.php',directory/'bin/router.php')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            host='127.0.0.1:'+str(sock.getsockname()[1])
        base='http://'+host+'/local/'
        browser=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM'),chromium_sandbox=True)
        srv=subprocess.Popen(['php','-n','-S',host,'-t','httpdocs','bin/router.php'],
                             cwd=directory,stderr=subprocess.DEVNULL)
        try:
            time.sleep(.2)
            assert srv.poll() is None
            # Deliberately change a single byte in a temporary copy only.
            model=site/'vendor/pl-0.22.tar.gz'
            def toggle():
                with model.open('r+b') as handle:
                    b=handle.read(1)[0]
                    handle.seek(0)
                    handle.write(bytes([b^1]))
            toggle()
            ctx=browser.new_context()
            pg=ctx.new_page()
            pg.goto(base+'notices.txt')
            result=pg.evaluate(SETUP)
            assert result=='refused',result
            assert not pg.evaluate('navigator.serviceWorker.controller!==null')
            ctx.close()
            toggle()
            ctx=browser.new_context()
            pg=ctx.new_page()
            pg.goto(base+'notices.txt')
            result=pg.evaluate(SETUP)
            assert result=='ready',result
            pg.close()
            srv.terminate()
            srv.wait(5)
            ctx.set_offline(True)
            pg=ctx.new_page()
            response=pg.goto(base+'notices.txt')
            assert response.from_service_worker
            assert pg.evaluate('crossOriginIsolated && !navigator.onLine')
            observed=pg.evaluate(READ,[base+k for k in ASSETS])
            expected=[(site/f).stat().st_size for f in ASSETS]
            assert observed==expected,(observed,expected)
            return dict(browser=browser.version,ok=True,offline=True,server_stopped=True,
                        corrupt_model_refused=True,worker_fetches=len(ASSETS),asset_bytes=sum(observed))
        finally:
            if srv.poll() is None:srv.terminate();srv.wait(5)
            browser.close()

if __name__=='__main__':print(json.dumps(run()))
