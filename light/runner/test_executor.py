"""Workflow boundaries and deliberate failures. Native success is exercised in bench/dev2."""
from pathlib import Path
import tempfile,unittest,os,json,threading,http.client,sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
from runner import executor as x, kiosk

class Flows(unittest.TestCase):
    def test_interrupted_desktop(self):
        import fcntl
        with tempfile.TemporaryDirectory() as dest:
            path=Path(dest)/"latest.json"
            x.store(path,dict(status="running",stage="uno"))
            with (path.parent/".lock").open("w") as f:
                fcntl.flock(f,fcntl.LOCK_EX)
                self.assertEqual(kiosk.snapshot(path)["status"],"running")
            self.assertEqual(kiosk.snapshot(path)["error"],"Interrupted")
            self.assertEqual(json.loads(path.read_text())["status"],"running")
    def test_plans(self):
        self.assertEqual(x.plan('report',True)['steps'],['voice','pty','web','uno','tts'])
        self.assertNotIn('web',x.plan('documents')['steps'])
        self.assertNotIn('report.odt',x.plan('audit')['files'])
        with self.assertRaises(ValueError):x.plan('audit',True)
        with self.assertRaises(ValueError):x.plan('exec')
    def test_parse(self):
        self.assertEqual(x.parse_csv('Nazwa;Kwota\nKoło;0,03\nRama;2.5'.encode()),[['Koło',3],['Rama',250]])
        self.assertEqual(sum(r[1] for r in x.parse_csv(x.SHEET.read_bytes())),45000)
    def test_bad_rows(self):
        for text in ('x;y\n=SUM();2','x;y\nA;1.001','x;y\nA;inf','x;y\nA;-10','x;y\n;2','a,b',''):
            with self.assertRaises(ValueError):x.parse_csv(text.encode())
    def test_voice_cancel(self):
        with tempfile.TemporaryDirectory() as dest, patch.object(x.voice,'recognize',return_value='anuluj'),patch.object(x.tui,'check') as mock:
            with self.assertRaises(ValueError):x.execute([['A',7]],base=dest,voice_file=x.SAMPLE)
            self.assertFalse(mock.called)
            self.assertEqual(json.loads((Path(dest)/'latest.json').read_text())['status'],'failed')
    def test_ocr_disagreement(self):
        with tempfile.TemporaryDirectory() as dest,patch.object(x.web_ocr,'visit',return_value={'amountCents':4,'ocrCents':5}),patch.object(x.office_uno,'produce') as mock:
            with self.assertRaises(ValueError):x.execute([['A',4]],base=dest)
            self.assertFalse(mock.called)
            rec=json.loads((Path(dest)/'latest.json').read_text())
            self.assertEqual((rec['stage'],rec['finished']),('web',['pty']))
    def test_partial_office(self):
        with tempfile.TemporaryDirectory() as dest,patch.object(x.office_uno,'produce',return_value={'amountCents':4,'writerReadBack':False}),patch.object(x.voice,'speak') as mock:
            with self.assertRaises(ValueError):x.execute([['A',4]],base=dest,workflow='documents')
            self.assertFalse(mock.called)
    def test_missing_outputs(self):
        with tempfile.TemporaryDirectory() as dest,patch.object(x.web_ocr,'visit',return_value={'amountCents':4,'ocrCents':4}),patch.object(x.voice,'speak',return_value={}):
            with self.assertRaises(ValueError):x.execute([['A',4]],base=dest,workflow='audit')
            self.assertEqual(json.loads((Path(dest)/'latest.json').read_text())['stage'],'verify')
    def test_no_public_route(self):
        self.assertNotIn(b'/task/start',server.page(bridge=False))
        self.assertNotIn(b'/task/start',server.page(True, True))
        self.assertIn(b'/task/start',server.page(True,True,task_key='fixture'))
    def test_non_desktop(self):
        with patch.dict(os.environ,{'PAGEVM_AUTO':'0'}):
            with self.assertRaises(RuntimeError):x.execute([['A',4]],desktop=True)
    def test_concurrent(self):
        import fcntl
        with tempfile.TemporaryDirectory() as td,(Path(td)/'.lock').open('w') as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            with self.assertRaises(RuntimeError):x.execute([['A',7]],base=td)
    def test_local_gate(self):
        s=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        s.key='fixture';s.automation=True;s.internal=True
        threading.Thread(target=s.serve_forever,args=(.01,),daemon=True).start()
        host='http://127.0.0.1:'+str(s.server_port)
        def post(data,who=host,key='fixture'):
            conn=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=4)
            conn.request('POST','/task/start',json.dumps(data),{'Origin':who,'X-PageVM-Task':key,'Content-Type':'application/json'})
            response=conn.getresponse();response.read();conn.close()
            return response.status
        try:
            data={'rows':[['A',7]],'voice':True}
            self.assertEqual(post(data,who='https://invalid.test'),403)
            self.assertEqual(post(data,key=''),403)
            self.assertEqual(post(dict(data,command='exit')),400)
            self.assertEqual(post(dict(data,rows=[['=1',4]])),400)
            with patch.object(x,'execute') as mock:
                self.assertEqual(post(data),202)
                with kiosk.lock:pass
                self.assertTrue(mock.called)
        finally:s.shutdown();s.server_close()

if __name__=='__main__':unittest.main()
