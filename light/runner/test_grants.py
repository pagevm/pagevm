"""Loopback HTTP authorization tests. Fake adapters isolate policy from desktop performance."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch
import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import runner
import server
from runner import grants,kiosk,executor
from runner.test_dsl import audio,web,office

TOTAL='TOTAL SHOW'
AUDIT='AUDIT OCR'


class AutomationGrants(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.home=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        (self.home/'Downloads').mkdir()
        stack.enter_context(patch.dict(os.environ,HOME=str(self.home),PAGEVM_AUTO='1'))
        stack.enter_context(patch.object(executor,'AREA',self.home/'Stan/jobs'))
        stack.enter_context(patch.object(executor.voice,'speak',audio))
        stack.enter_context(patch.object(executor.office_uno,'produce',office))
        stack.enter_context(patch.object(executor.web_ocr,'visit',web))
        self.speech=Mock()
        self.speech.recognize.return_value={'transcript':'suma i kontrola'}
        self.speech.expected_dsl.return_value=[TOTAL,AUDIT]
        stack.enter_context(patch.object(runner,'speech',self.speech,create=True))
        self.srv=self.new_server()
        self.addCleanup(self.settle)
        self.config=dict(ops=[TOTAL],maxRows=2,maxCents=1200,maxRuns=2,ttlSec=30,voice=True)
        self.manual=dict(rows=[['Koło',502],['Rama',309]],voice=False,dsl=[TOTAL],requestId='a'*32)

    def settle(self):
        self.assertTrue(kiosk.lock.acquire(timeout=6))
        kiosk.lock.release()

    def new_server(self):
        srv=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        srv.internal=True
        srv.automation=True
        srv.key='unit-test-session'
        threading.Thread(target=srv.serve_forever,args=(.01,),daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def request(self,route,body,srv=None,extra=None):
        srv=srv or self.srv
        conn=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=6)
        headers={'Origin':'http://127.0.0.1:'+str(srv.server_port),'X-PageVM-Task':srv.key,
                 'Content-Type':'audio/wav' if route=='listen' else 'application/json'}
        if extra:headers.update(extra)
        try:
            conn.request('POST','/task/'+route,body if isinstance(body,bytes) else json.dumps(body),headers)
            response=conn.getresponse()
            return response.status,json.loads(response.read())
        finally:
            conn.close()

    def grant(self,**changes):
        status,body=self.request('grant',dict(self.config,**changes))
        self.assertEqual(status,200)
        self.assertRegex(body['grantId'],'^[0-9a-f]{64}$')
        self.assertGreater(body['expiresAt'],time.time()*1000)
        self.assertEqual(body['remaining'],changes.get('maxRuns',2))
        return body['grantId']

    def task(self,token,**changes):
        return {**self.manual,'grantId':token,'source':'text',**changes}

    def listen(self,token,raw=b'audio'):
        return self.request('listen',raw,extra={'X-PageVM-Grant':token})

    def test_strict_grant_schema(self):
        for field,(lo,hi) in grants.LIMITS.items():
            for value in (lo-1,hi+1,True,'3',3.3,None):
                with self.subTest(field=field,value=value):
                    self.assertEqual(self.request('grant',{**self.config,field:value})[0],400)
        for changes in (dict(ops=[]),dict(ops=[TOTAL,TOTAL]),dict(ops=[{}]),dict(ops=[TOTAL,'CALC XLSX']),
                        dict(voice=1),dict(other=True)):
            self.assertEqual(self.request('grant',{**self.config,**changes})[0],400)
        self.assertEqual(self.request('grant',b'{"ops":[],"ops":[]}')[0],400)
        self.assertIsNone(grants.current(self.srv))

    def test_unauthenticated_or_cross_origin(self):
        for header in ({'X-PageVM-Task':'bad'},{'Origin':'http://example.invalid'},
                       {'Sec-Fetch-Site':'cross-site'},{'Content-Type':'text/plain'}):
            self.assertEqual(self.request('grant',self.config,extra=header)[0],403)
        self.assertIsNone(grants.current(self.srv))

    def test_one_active_per_server_no_leakage(self):
        old=self.grant()
        active=self.grant()
        self.assertNotEqual(old,active)
        for token in (old,'','0'*64,None):
            self.assertEqual(self.request('start',self.task(token))[0],403)
            self.assertEqual(self.request('revoke',dict(grantId=token))[0],403)
        self.assertEqual(self.request('start',self.task(active),srv=self.new_server())[0],403)
        self.assertEqual(self.request('start',self.manual)[0],403)
        self.assertEqual(self.request('start',dict(rows=self.manual['rows'],voice=True))[0],403)
        self.assertFalse(executor.AREA.exists())
        self.assertEqual(self.request('revoke',dict(grantId=active))[0],200)
        self.assertEqual(self.request('start',self.task(active))[0],403)
        self.assertEqual(self.request('start',self.manual)[0],202)
        self.settle()
        for file in self.home.rglob('*'):
            if file.is_file():self.assertNotIn(active.encode(),file.read_bytes())

    def test_expiry_by_monotonic_or_wall_clock(self):
        for attr in ('deadline','expires_at'):
            token=self.grant()
            setattr(self.srv._pagevm_grant,attr,0)
            self.assertEqual(self.request('start',self.task(token))[0],403)
            self.assertEqual(self.listen(token)[0],403)
        self.speech.recognize.assert_not_called()
        self.assertFalse(executor.AREA.exists())

    def test_limits_and_implicit_effects(self):
        for dsl,ops in (
            (['CALC ODS'],[TOTAL,'CALC ODS']),
            (['WRITER PDF'],[TOTAL,'WRITER PDF','WRITER ODT']),
            ([AUDIT],[AUDIT]),
            (['REPORT PACK'],[TOTAL,'REPORT PACK']),
            (['CALC ODS',AUDIT],list(executor.COMMANDS-{'REPORT PACK'})),
            ([TOTAL,'WRITER ODT'],[TOTAL]),
        ):
            token=self.grant(ops=ops)
            self.assertEqual(self.request('start',self.task(token,dsl=dsl))[0],403)
        token=self.grant()
        for rows in ([['a',1201]],[['a',900],['b',301]],[['a',0],['b',0],['c',0]]):
            self.assertEqual(self.request('start',self.task(token,rows=rows))[0],403)
        self.assertFalse(executor.AREA.exists())
        self.assertEqual(self.request('start',self.task(token,rows=[['a',1200]]))[0],202)
        self.settle()

    def test_accept_complete_office_and_combined_scope(self):
        token=self.grant(ops=sorted(grants.EFFECTS['documents']))
        status,data=self.request('start',self.task(token,dsl=['CALC ODS','WRITER PDF']))
        self.assertEqual((status,data['workflow'],data['remaining']),(202,'documents',1))
        self.settle()
        token=self.grant(ops=sorted(executor.COMMANDS))
        status,data=self.request('start',self.task(token,dsl=[AUDIT,'CALC ODS'],requestId='b'*32))
        self.assertEqual((status,data['workflow'],data['remaining']),(202,'report',1))
        self.settle()
        self.assertNotIn(token,str(data))
        self.assertTrue(kiosk.read_state(executor.AREA/'latest.json')['verified'])

    def test_replay_does_not_consume_quota(self):
        token=self.grant()
        with executor.acquire(executor.AREA):
            self.assertEqual(self.request('start',self.task(token))[0],409)
        self.assertEqual(self.request('start',self.task(token))[1]['remaining'],1)
        self.settle()
        self.assertEqual(self.request('start',self.task(token))[0],409)
        self.assertEqual(self.request('start',self.task(token,requestId='b'*32))[1]['remaining'],0)
        self.settle()
        self.assertEqual(self.request('start',self.task(token,requestId='c'*32))[0],403)
        self.assertEqual(self.request('start',self.manual)[0],403)

    def test_concurrent_one_run(self):
        token=self.grant(maxRuns=1)
        barrier=threading.Barrier(4)
        def submit(i):
            barrier.wait(timeout=4)
            return self.request('start',self.task(token,requestId=str(i)*32))[0]
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes=sorted(pool.map(submit,range(4)))
        self.assertEqual(outcomes,[202,403,403,403])
        self.settle()
        self.assertEqual(len(list((self.home/'Downloads').glob('*.zip'))),1)

    def test_voice_scope_and_transcript(self):
        token=self.grant(voice=False)
        self.assertEqual(self.listen(token)[0],403)
        self.assertEqual(self.request('listen',b'audio')[0],403)
        self.assertEqual(self.request('start',self.task(token,source='voice'))[0],403)
        self.speech.recognize.assert_not_called()
        token=self.grant(ops=[TOTAL,AUDIT])
        plan=self.task(token,source='voice',dsl=[TOTAL,AUDIT])
        self.assertEqual(self.request('start',plan)[0],403)
        self.assertEqual(self.listen(token)[0],200)
        self.assertEqual(self.request('start',{**plan,'dsl':[TOTAL]})[0],403)
        self.assertEqual(self.request('start',plan)[0],202)
        self.settle()
        self.assertEqual(self.request('start',{**plan,'requestId':'b'*32})[0],403)
        self.assertTrue(kiosk.read_state(executor.AREA/'latest.json')['verified'])

    def test_listen_rejects_bad_audio_and_clears_previous_result(self):
        token=self.grant(ops=[TOTAL,AUDIT])
        self.assertEqual(self.listen(token)[0],200)
        self.speech.recognize.side_effect=ValueError()
        self.assertEqual(self.listen(token)[0],422)
        self.assertEqual(self.request('start',self.task(token,source='voice',dsl=[TOTAL,AUDIT]))[0],403)
        self.speech.recognize.side_effect=RuntimeError()
        self.assertEqual(self.listen(token)[0],503)
        self.assertEqual(self.listen(token,b'')[0],400)
        self.assertEqual(self.request('listen',b'',extra={'Content-Length':'700001','X-PageVM-Grant':token})[0],400)

    def test_revoke_during_recognition(self):
        token=self.grant(ops=[TOTAL,AUDIT])
        entered=threading.Event()
        resume=threading.Event()
        def recognizer(raw):
            entered.set()
            resume.wait(6)
            return {'transcript':'suma i kontrola'}
        self.speech.recognize.side_effect=recognizer
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(self.listen,token)
            try:
                self.assertTrue(entered.wait(4))
                self.assertEqual(self.request('revoke',dict(grantId=token))[0],200)
            finally:resume.set()
            self.assertEqual(pending.result()[0],403)
        self.assertFalse(executor.AREA.exists())

if __name__=='__main__':unittest.main()
