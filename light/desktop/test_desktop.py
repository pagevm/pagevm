"""Loopback HTTP, WebSocket and synthetic RFB tests. No Docker or internet needed."""
import asyncio
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'desktop'))
sys.path.insert(0,str(HERE))
import desk
import server
import bridge


class Features(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.enterContext(patch.object(desk,'HOME',self.root))
        self.enterContext(patch.dict(os.environ,{'PAGEVM_OFFICE':'0','PAGEVM_INTERNET':'1'}))

    def test_browser_only(self):
        desk.Workbench().prepare()
        self.assertTrue((self.root/'Wejscie').is_dir())
        self.assertEqual(list((self.root/'Downloads').iterdir()),[])
        for name in ('writer','calc','nonsense'):
            with self.assertRaises(ValueError):
                desk.launch_command(name)
        args=desk.launch_command('browser')
        self.assertEqual(args[-1],'https://example.org/')
        self.assertIn('--proxy-server=http://gateway:3128',args)
        self.assertIn('--proxy-bypass-list=<-loopback>',args)
        self.assertNotIn('--no-sandbox',args)

    def test_restore_and_offline(self):
        os.environ['PAGEVM_INTERNET']='0'
        self.assertEqual(desk.launch_command('browser')[-1],'about:blank')
        profile=self.root/'.config/inner'
        (profile/'Default/Sessions').mkdir()
        (profile/'Default/Preferences').write_text('{"saved":true}')
        (profile/'SingletonLock').symlink_to('dead-host')
        self.assertEqual(desk.launch_command('browser')[-1],'--restore-last-session')
        self.assertTrue(json.loads((profile/'Default/Preferences').read_text())['saved'])
        self.assertFalse((profile/'SingletonLock').is_symlink())

    def test_writer_and_calc_paths(self):
        # Do not execute external applications during these checks.
        with patch.object(desk,'office_ready',return_value=True):
            downloads=self.root/'Downloads'
            downloads.mkdir()
            for name,filename in [('writer','tekst.odt'),('calc','arkusz.ods')]:
                doc=downloads/filename
                doc.write_bytes(b'changed')
                args=desk.launch_command(name)
                self.assertEqual(args[-1],str(doc))
                self.assertEqual(args[-2],'--'+name)
                self.assertEqual(doc.read_bytes(),b'changed')
                doc.unlink()
                doc.symlink_to(self.root/'.private')
                with self.assertRaises(ValueError):
                    desk.launch_command(name)

    def test_shell_guard_arguments(self):
        for args in [['bad'],['wgraj'],['wgraj','../'],['--x'],['benchmark','abc']]:
            result=subprocess.run(['sh',str(HERE/'launch.sh'),*args],capture_output=True,env={'PATH':'/usr/bin:/bin'})
            self.assertNotEqual(result.returncode,0)
        self.assertIn('office',subprocess.check_output(['sh',str(HERE/'launch.sh'),'--help'],text=True))

    def test_service_separation(self):
        src=(HERE/'compose.yaml').read_text()
        self.assertIn('127.0.0.1:${PAGEVM_PORT:-6083}:6083',src)
        self.assertNotIn('privileged',src)
        self.assertEqual(src.count('cap_drop: [ALL]'),2)
        self.assertEqual(src.count('no-new-privileges:true'),2)
        self.assertIn('seccomp=./seccomp-chromium.json',src)
        self.assertNotIn('--no-sandbox',(HERE/'server.py').read_text())
        self.assertIn('python3-websockets',(HERE/'Dockerfile').read_text())


def get(port,path,host=None):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
    try:
        c.request('GET',path,headers={'Host':host} if host else {})
        r=c.getresponse()
        return r.status,dict((k.lower(),v) for k,v in r.getheaders()),r.read()
    finally:
        c.close()


class LocalBridge(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.board=desk.Workbench()
        self.enterContext(patch.dict(os.environ,{'PAGEVM_OFFICE':'0','PAGEVM_INTERNET':'1'}))
        self.ws=await self.enterAsyncContext(serve(self.board.connect,'127.0.0.1',0,process_request=self.board.routes))
        self.port=self.ws.sockets[0].getsockname()[1]
        host=f'127.0.0.1:{self.port}'
        self.enterContext(patch.object(desk,'HOST',host))
        self.enterContext(patch.object(desk,'ORIGIN','http://'+host))

    async def test_embedded_http(self):
        status,headers,html=await asyncio.to_thread(get,self.port,'/?app=browser')
        self.assertEqual(status,200)
        self.assertIn('frame-ancestors http://127.0.0.1:8080',headers['content-security-policy'])
        self.assertIn(self.board.token.encode(),html)
        self.assertIn(b'data-office="0"',html)
        self.assertEqual((await asyncio.to_thread(get,self.port,'/desk.mjs'))[0],200)
        self.assertEqual((await asyncio.to_thread(get,self.port,'/novnc.mjs'))[0],200)
        self.assertEqual((await asyncio.to_thread(get,self.port,'/health'))[0],200)
        self.assertEqual((await asyncio.to_thread(get,self.port,'/secret'))[0],404)
        self.assertEqual((await asyncio.to_thread(get,self.port,'/','outside'))[0],403)

    async def test_websocket_refusals(self):
        async def reject(app,origin,key):
            uri=f'ws://{desk.HOST}/view/{app}/{key}'
            with self.assertRaises(InvalidStatus) as ctx:
                async with connect(uri,origin=origin,proxy=None):
                    self.fail('unexpected connection')
            self.assertEqual(ctx.exception.response.status_code,403)
        for args in [('browser','https://invalid.invalid',self.board.token),('browser',desk.ORIGIN,'invalid'),
                     ('calc',desk.ORIGIN,self.board.token),('writer',desk.ORIGIN,self.board.token)]:
            await reject(*args)

    async def test_rfb_on_websocket(self):
        hello=b'RFB 003.008\n'
        received=asyncio.Event()
        async def peer(reader,writer):
            writer.write(hello)
            try:
                data=await reader.readexactly(len(hello))
                if data==hello:
                    received.set()
                await reader.read()
            finally:
                writer.close()
        async with await asyncio.start_server(peer,'127.0.0.1',0) as fake:
            self.board.live['browser']=SimpleNamespace(wait=asyncio.Event().wait)
            port=fake.sockets[0].getsockname()[1]
            with patch.object(self.board,'launch',AsyncMock(return_value=port)):
                async with asyncio.timeout(6):
                    async with connect(f'ws://{desk.HOST}/view/browser/{self.board.token}',origin=desk.ORIGIN,proxy=None) as ws:
                        self.assertEqual(await ws.recv(),hello)
                        await ws.send(hello)
                        await received.wait()

    async def test_outer_http_assets(self):
        async with serve(bridge.proxy,'127.0.0.1',0,process_request=server.routes('a'*48)) as outer:
            port=outer.sockets[0].getsockname()[1]
            host='127.0.0.1:'+str(server.PORT)
            for path in ('/','/tiger.mjs','/novnc/core/rfb.js'):
                status,_,body=await asyncio.to_thread(get,port,path,host)
                self.assertEqual(status,200)
                self.assertNotIn(b'a'*48,body)
                if path.endswith('.js'):
                    self.assertEqual(body,(HERE/'novnc.mjs').read_bytes())
            self.assertEqual((await asyncio.to_thread(get,port,'/rfb/bad',host))[0],403)
            self.assertEqual((await asyncio.to_thread(get,port,'/','invalid'))[0],403)


if __name__=='__main__':
    unittest.main()
