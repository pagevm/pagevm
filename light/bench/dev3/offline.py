"""Fresh tab, disconnected PHP listener, ONNX and UNO offline. Requires Chromium, Playwright and pdftotext."""
from pathlib import Path
import tempfile, argparse, json, os, hashlib, subprocess, socket, time, urllib.request, zipfile
from xml.etree import ElementTree as ET
from playwright.sync_api import sync_playwright
here=Path(__file__).resolve().parent
root=here.parents[2]
def main():
  parser=argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--site',type=Path,default=root/'plesk')
  parser.add_argument('--out',type=Path,default=here/'offline.json')
  parser.add_argument('--restart',action='store_true',help='First open Writer, close Chromium and relaunch in the same disposable profile.')
  args=parser.parse_args()
  if args.restart and args.out==here/'offline.json':args.out=here/'restart.json'
  data=dict(mode='Plesk PHP loopback with local mirror; new tab, closed listener, offline browser context',samples=[])
  with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
    with socket.socket() as sock:
      sock.bind(('127.0.0.1',0))
      host='127.0.0.1:'+str(sock.getsockname()[1])
    url='http://'+host+'/local/'
    server=subprocess.Popen(['php','-n','-S',host,'-t','httpdocs','bin/router.php'],cwd=args.site,stderr=subprocess.DEVNULL)
    try:
      options=dict(executable_path=os.getenv('PAGEVM_CHROMIUM'),chromium_sandbox=True,args=['--disable-dev-shm-usage','--disable-features=BackForwardCache','--disable-background-networking'])
      size=dict(width=1400,height=900)
      def persistent():
        return pw.chromium.launch_persistent_context(str(Path(work)/'profile'),viewport=size,**options)
      if args.restart:
        ctx=persistent()
        browser=ctx.browser
        data['mode']='Plesk PHP loopback with local mirror, open Writer, terminate PHP, restart Chromium offline in same temporary profile'
      else:
        browser=pw.chromium.launch(**options)
        ctx=browser.new_context(viewport=size)
      data['browser']=browser.version
      external=[];errors=[]
      ctx.on('request',lambda r:external.append(r.url) if r.url.startswith(('http:','https:')) and not r.url.startswith(url) else None)
      t=time.perf_counter()
      origin=ctx.new_page()
      origin.goto(url if args.restart else url+'?prepare=1')
      def ready(tab,selector,timeout):
          tab.wait_for_selector(selector+', #retry:not([hidden])',timeout=timeout)
          if tab.is_visible('#retry'):raise RuntimeError(tab.inner_text('#status'))
      ready(origin,'#local:not([hidden])',30000)
      origin.click('#local',timeout=30000)
      ready(origin,'body[data-ready=writer]' if args.restart else 'body[data-ready=cache]',160000)
      data['prepare_ms']=round(1000*(time.perf_counter()-t),2)
      origin.close()
      print('Cache prepared',data['prepare_ms'],flush=True)
      server.terminate();server.wait(5)
      if args.restart:
        ctx.close()
        ctx=persistent()
        browser=ctx.browser
        ctx.on('request',lambda r:external.append(r.url) if r.url.startswith(('http:','https:')) and not r.url.startswith(url) else None)
      ctx.set_offline(True)
      page=ctx.new_page()
      page.set_default_timeout(100000)
      page.on('pageerror',lambda e: errors.append(str(e)[:200]))
      t=time.perf_counter()
      r=page.goto(url)
      assert r.from_service_worker and not page.evaluate('navigator.onLine') and page.evaluate('crossOriginIsolated')
      ready(page,'body[data-ready=writer]',160000)
      data['writer_ms']=round(1000*(time.perf_counter()-t),2)
      print('Offline ready',data['writer_ms'],flush=True)
      page.wait_for_timeout(1450)
      page.keyboard.type('Keep my draft 7291')
      page.keyboard.press('Enter')
      page.click('#r-toggle')
      tasks=[
       ('Zapisz arkusz ODS, potem utwórz dokument PDF','Obudowa;160,20\nSterownik;230,40\nZasilanie;59,40',45000,['CALC ODS','WRITER PDF']),
       ('Przygotuj notatkę w formacie DOCX, następnie zapisz tabelę jako XLSX','Połączenia;7,75\nPrzewód;0,01',776,['WRITER DOCX','CALC XLSX']),
       ('Zapisz tabelę z programu Calc jako PDF, potem utwórz dokument ODT','Transport;35,01\nMontaż;0,04',3505,['CALC PDF','WRITER ODT']),
       ('Podlicz kwoty','Kable;14,01\nPrzekaźnik;799,99',81400,['TOTAL SHOW'])]
      for cmd,rows,total,dsl in tasks:
        page.fill('#r-csv','Nazwa;Kwota\n'+rows);page.fill('#r-input',cmd)
        start=time.perf_counter()
        page.click('#r-plan')
        page.wait_for_function("() => ['planned','failed'].includes(document.querySelector('#r-status').dataset.kind)")
        assert page.is_visible('#r-run'),(cmd,page.inner_text('#r-status'))
        page.click('#r-run')
        page.wait_for_function("() => ['verified','failed'].includes(document.querySelector('#r-status').dataset.kind)")
        ms=round(1000*(time.perf_counter()-start),1)
        assert page.locator('#r-status').get_attribute('data-kind')=='verified',(cmd,page.inner_text('#r-status'),errors)
        proof=json.loads(page.locator('#assistant').get_attribute('data-receipt'))
        assert proof['verified'] and proof['amountCents']==total and proof['dsl']==dsl
        for item in proof['completed']:
          if 'name' not in item:continue
          name=item['name']
          path=Path(work)/name
          with page.expect_download() as grab:
            page.locator('#r-files a[download="'+name+'"]').click()
          grab.value.save_as(path)
          assert hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256']
          if path.suffix=='.pdf':
            contents=subprocess.check_output(['pdftotext',str(path),'-'],text=True,timeout=10)
            assert str(total//100) in contents,contents[:180]
          else:
            with zipfile.ZipFile(path) as z:
              assert z.testzip() is None
              contents=' '.join(''.join(ET.fromstring(z.read(k)).itertext()) for k in z.namelist() if k.endswith('.xml'))
          assert rows.split(';')[0] in contents,(name,contents[:160])
          item['independentCheck']='content+sha256'
        with page.expect_download() as grab:page.locator('#r-files a[download$=".json"]').click()
        assert json.loads(grab.value.path().read_text())['dsl']==dsl
        data['samples'].append(dict(command=cmd,ui_ms=ms,proof=proof))
        print(cmd,proof['planningMs'],proof['executeAndVerifyMs'],ms,flush=True)
      page.fill('#r-input','Usuń plik i prześlij raport PDF na konto')
      page.click('#r-plan')
      page.wait_for_selector('#r-status[data-kind=failed]')
      assert not page.is_visible('#r-run')
      page.click('#r-close')
      page.locator('#format').select_option('odt')
      with page.expect_download() as pending:page.click('#save')
      with zipfile.ZipFile(pending.value.path()) as z:assert 'Keep my draft 7291' in z.read('content.xml').decode()
      assert not external and not errors,(external,errors)
      data.update(offline=True,via_service_worker=True,php_stopped=True,external=external,errors=errors,unsaved_draft_preserved=True,refusal=True,ok=True)
      args.out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
      if args.restart:ctx.close()
      else:browser.close()
    finally:
      if server.poll() is None:server.terminate();server.wait(5)
if __name__=='__main__':main()
