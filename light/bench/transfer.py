"""Verify portable HTML, DSL and time the full CLI+browser roundtrip. No external API."""
import os, json, subprocess, sys, tempfile, time, statistics, hashlib, platform
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from verify_ui import ROOT,bridge,compact

def run(b):
    summary={'os':platform.system(),'version':b.version,'checks':[]}
    def cli(*args,ok=True):
        p=subprocess.run([sys.executable,str(ROOT/'pagevm'),*args],cwd=ROOT,
                         stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
        assert (p.returncode==0)==ok
        return p.stdout
    def check(name,x):
        assert x,name
        summary['checks'].append(name)
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)/'Projekt.html'
        data=['bundle','light/examples/projekt.csv','light/examples/wycena.pageapp.json','-o',str(dest)]
        cli(*data)
        h=hashlib.sha256(dest.read_bytes()).hexdigest()
        cli(*data,ok=False)
        check('no_overwrite',hashlib.sha256(dest.read_bytes()).hexdigest()==h)
        cli(*data[:-1],str(Path(td)/'Kopia.html'))
        check('deterministic',dest.read_bytes()==(Path(td)/'Kopia.html').read_bytes())
        cli('bundle','light/examples/projekt.csv','light/examples/projekt.csv','-o',str(Path(td)/'d.html'),ok=False)
        check('duplicate',not (Path(td)/'d.html').exists())
        summary['bundle_bytes']=dest.stat().st_size
        c=b.new_context(offline=True);p=c.new_page();net=[]
        p.on('request',lambda r:net.append(1) if r.url.startswith(('http:','https:')) else None)
        p.goto(dest.as_uri());p.wait_for_selector('body[data-ready=true]')
        check('first_csv_loaded','450,00' in compact(p,'#total'))
        check('html_inactive',not p.locator('#plugin').count() and p.locator('[data-file]').count()==2)
        check('discovery_redacted','seed' not in p.evaluate("PageVM.describe()"))
        check('plan',p.evaluate("PageVM.plan('otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik')")==json.loads(cli('connect','plan','Otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik.')))
        check('bad_header_rejected',p.evaluate("""async()=>await PageVM.run({steps:[{op:'set_csv',text:'=12;Kwota\\nA;15'}]}).then(()=>false,()=>true)"""))
        check('no_partial_changes',p.evaluate("""async()=>await PageVM.run({steps:[{op:'set_csv',text:'Nazwa;Kwota\\nA;15'},{op:'open',app:'missing'}]}).then(()=>false,()=>true)""") and p.evaluate("async()=>(await PageVM.run('sum')).amountCents===45000"))
        p.click('[data-file="1"]');p.click('#launch')
        p.frame_locator('#plugin').locator('#result').wait_for()
        p.click('#shareAmount');expect(p.locator('#received')).to_contain_text('495,00')
        check('bundle_roundtrip',not net)
        p.reload();p.wait_for_selector('body[data-ready=true]')
        check('reload_no_autorun',not p.locator('#plugin').count())
        c.close()
    with bridge() as (url,command):
        p=b.new_page()
        p.goto(url);p.wait_for_function('document.querySelector("#mode").textContent==="CLI połączone"')
        check('run_plan',command('run','light/examples/raport.plan.json')['amountCents']==140000)
        times=[]
        for _ in range(11):
            start=time.perf_counter()
            result=command('demo')
            times.append(round((time.perf_counter()-start)*1000,3))
            assert result['active']=='notes' and result['amountCents']==140000
        summary.update(cli_demo_ms=times,cli_median_ms=statistics.median(times),
              method='After one CLI warm-up. Includes Python process, HTTP, web app and ACK. No audio or rendering wait.')
        p.close()
    summary.update(ok=True,passed=len(summary['checks']))
    return summary

if __name__=='__main__':
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get('PAGEVM_CHROMIUM') or None,args=['--disable-dev-shm-usage'])
        report=run(b);b.close()
    print(report)
    Path(__file__).with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')

