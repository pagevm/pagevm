"""Contract, HTTP handoff, replay, proof and integrity tests. No GUI/network services required."""
import hashlib, http.client, json, os, shutil, sys, tempfile, threading, unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
from runner import executor as x, kiosk

def sha(b):return hashlib.sha256(b).hexdigest()

def audio(out,total):
    raw=str(total).encode()
    (out/'result.wav').write_bytes(raw)
    return dict(sha256=sha(raw),frames=1)

def web(out,rows,total):
    raw=b'fixture'
    (out/'total.png').write_bytes(raw)
    return dict(ok=True,amountCents=total,rows=len(rows),chartBars=len(rows),ocrCents=total,
                imageSHA256=sha(raw),blockedRequests=0,pageErrors=0)

def office(out,rows,total):
    for name in x.OUTPUTS['uno']:(out/name).write_bytes(b'fixture')
    return dict(ok=True,amountCents=total,rows=len(rows),calcReadBack=True,writerReadBack=True,pdfHeader=True)

class DSL(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.home=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        (self.home/'Downloads').mkdir()
        stack.enter_context(patch.dict(os.environ,HOME=str(self.home),PAGEVM_AUTO='1'))
        stack.enter_context(patch.object(x,'AREA',self.home/'Stan/jobs'))
        self.raw=dict(rows=[['Koło',502],['Rama',309]],voice=False,dsl=['TOTAL SHOW'],requestId='b'*32)
        self.rid=self.raw['requestId']
        self.job=x.routed_job(self.rid)
        self.result=x.AREA/self.job/'result.json'

    def test_strict_input(self):
        for bad in [dict(dsl=[]),dict(dsl=None),dict(dsl=['']),dict(dsl=['TOTAL SHOW']*2),
                    dict(dsl=['WRITER ODT','AUDIT OCR','CALC ODS','TOTAL SHOW','REPORT PACK']),
                    dict(dsl=[{}]),dict(dsl=['TOTAL SHOW; x']),dict(dsl=['CALC XLSX']),dict(dsl=['WRITER DOCX']),
                    dict(voice=True),dict(voice=0),dict(requestId='A'*32),dict(requestId='../abc'),
                    dict(workflow='documents'),dict(rows=[['B',True]]),dict(rows=[['=1',1]])]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                kiosk.parse(json.dumps(dict(self.raw,**bad)).encode())
        with self.assertRaises(ValueError):kiosk.parse(b'{"voice":true,"voice":false,"rows":[["A",1]]}')

    def test_mapping(self):
        for codes,expected in [(['TOTAL SHOW'],'total'),(['WRITER PDF','TOTAL SHOW'],'documents'),
                              (['AUDIT OCR','TOTAL SHOW'],'audit'),(['CALC ODS','WRITER ODT'],'documents'),
                              (['CALC ODS','AUDIT OCR'],'report'),(['REPORT PACK','TOTAL SHOW'],'report')]:
            self.assertEqual(x.route(codes),expected)

    def test_real_pty_simulated_adapters(self):
        with patch.object(x.voice,'speak',audio),patch.object(x.web_ocr,'visit',web),patch.object(x.office_uno,'produce',office):
            for i,op in enumerate(('WRITER ODT','TOTAL SHOW','AUDIT OCR','REPORT PACK')):
                rid=str(i)*32
                result=x.execute(self.raw['rows'],desktop=True,workflow=x.route([op]),source='kiosk',
                                 dsl=[op],request_id=rid)
                self.assertTrue(result['verified'])
                path=x.AREA/result['job']/'result.json'
                self.assertTrue(kiosk.read_state(path,rid)['verified'])
                self.assertEqual(kiosk.read_state(path,rid)['amountCents'],811)
                self.assertEqual(kiosk.read_state(path,rid)['rowsSHA256'],sha('[["Koło",502],["Rama",309]]'.encode()))
                if i==3:
                    for mutation in [dict(finished=[]),dict(files={}),dict(count=99),dict(amountCents=9999)]:
                        x.store(path,dict(result,**mutation))
                        self.assertFalse(kiosk.read_state(path,rid)['verified'])
                    x.store(path,result)
                    (path.parent/'terminal.txt').write_bytes(b'changed')
                    self.assertFalse(kiosk.read_state(path,rid)['verified'])
                if i==2:
                    (self.home/'Downloads'/(result['job']+'.zip')).write_bytes(b'broken')
                    self.assertFalse(kiosk.read_state(path,rid)['verified'])

    def test_adapter_count_mismatch(self):
        def wrong(*args):return dict(office(*args),rows=1)
        with patch.object(x.office_uno,'produce',wrong),patch.object(x.voice,'speak',audio):
            with self.assertRaises(ValueError):
                x.execute(self.raw['rows'],desktop=True,workflow='documents',source='kiosk',
                          dsl=['CALC ODS'],request_id=self.rid)
        self.assertEqual(kiosk.read_state(self.result,self.rid)['status'],'failed')
        self.assertFalse(any((self.home/'Downloads').iterdir()))

    def test_http_request_and_locks(self):
        srv=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        srv.internal=True;srv.automation=True;srv.key='fixture'
        threading.Thread(target=srv.serve_forever,args=(.01,),daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        def request(data=None,path='/task/start'):
            conn=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=5)
            conn.request('POST' if data else 'GET',path,json.dumps(data) if data else None,
                         {'Origin':'http://127.0.0.1:'+str(srv.server_port),'X-PageVM-Task':srv.key,
                          'Content-Type':'application/json'})
            response=conn.getresponse();body=json.loads(response.read());conn.close()
            return response.status,body
        query='/task/state?requestId='+self.rid
        self.assertEqual(request(path=query)[1]['status'],'idle')
        with x.acquire(x.AREA):self.assertEqual(request(self.raw)[0],409)
        reached=threading.Event()
        release=threading.Event()
        def paused(*args):
            reached.set()
            release.wait(5)
            return audio(*args)
        with patch.object(x.voice,'speak',paused):
            try:
                status,body=request(self.raw)
                self.assertEqual(status,202)
                self.assertEqual(body['requestId'],self.rid)
                self.assertTrue(reached.wait(4))
                self.assertEqual(request(dict(self.raw,requestId='c'*32))[0],409)
                with self.assertRaises(RuntimeError):x.execute(self.raw['rows'],desktop=True,workflow='total')
                self.assertEqual(request(path=query)[1]['status'],'running')
            finally:
                release.set()
                with kiosk.lock:pass
        self.assertTrue(request(path=query)[1]['verified'])
        self.assertEqual(request(dict(self.raw,rows=[['Changed',1]]))[0],409)
        self.assertEqual(request(path=query)[1]['amountCents'],811)
        self.assertEqual(request(path=query+'../')[0],404)
        self.assertEqual(request(path='/task/state')[1]['dsl'],['TOTAL SHOW'])

    @unittest.skipUnless(shutil.which('espeak-ng') or shutil.which('espeak'),'Requires local speech synthesizer')
    def test_real_total(self):
        result=x.execute(self.raw['rows'],desktop=True,workflow='total',source='kiosk',
                         dsl=['TOTAL SHOW'],request_id=self.rid)
        self.assertTrue(kiosk.read_state(self.result,self.rid)['verified'])
        self.assertEqual(result['finished'],['pty','tts'])
        self.assertEqual(set(result['files']),{'result.wav','terminal.txt'})

if __name__=='__main__':unittest.main()
