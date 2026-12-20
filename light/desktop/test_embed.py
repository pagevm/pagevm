"""Optional noVNC UI test against a generated 600x360 RFB framebuffer on loopback.
Requires Playwright Chromium and free ports 8079 and 8080. No Docker or internet.
"""
from contextlib import AsyncExitStack, suppress
from pathlib import Path
import asyncio
import os
import socket
import struct
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'desktop'))
sys.path.insert(0,str(HERE))
import desk
import server
from websockets.asyncio.server import serve


async def peer(reader,writer,keys,paint):
    try:
        # Version, no authentication, ServerInit, one synthetic rectangle.
        writer.write(b'RFB 003.008\n')
        await reader.readexactly(12)
        writer.write(b'\x01\x01')
        await reader.readexactly(1)
        writer.write(b'\0'*4)
        await reader.readexactly(1)
        flags=struct.pack('!BBBBHHHBBBxxx',32,24,0,1,255,255,255,16,8,0)
        writer.write(struct.pack('!HH',600,360)+flags+struct.pack('!I',4)+b'Test')
        await writer.drain()
        await reader.read(1024)
        if not paint.is_set():
            writer.write(struct.pack('!BBHHHHHi',0,0,1,0,0,600,360,0)+bytes([255,255,255,0])*(600*360))
            await writer.drain()
            await asyncio.wait_for(paint.wait(),15)
        writer.write(struct.pack('!BBHHHHHi',0,0,1,0,0,600,360,0)+b'\x40\x80\x90\x00'*(600*360))
        await writer.drain()
        while chunk:=await reader.read(16384):
            keys.extend(chunk)
    except (OSError,asyncio.IncompleteReadError):
        pass
    finally:
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()


async def ui(reader,writer):
    try:
        req=await reader.readuntil(b'\r\n\r\n')
        requested='browser' if req.startswith(b'GET /browser ') else 'writer'
        html=f'''<!doctype html><meta charset="utf-8">
<style>body{{margin:0}}iframe{{display:block;border:0;width:100vw;height:100vh}}</style>
<iframe src="http://127.0.0.1:8079/?app={requested}"></iframe>
<script>addEventListener('message',e=>{{
 const x=document.querySelector('iframe');
 if(e.source===x.contentWindow && e.origin==="http://127.0.0.1:8079" && e.data.type==="pagevm.desktop.close")x.remove()
}})</script>'''.encode()
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n'
                     b'Content-Security-Policy: frame-src http://127.0.0.1:8079\r\nConnection: close\r\n\r\n'+html)
        await writer.drain()
    except (OSError,asyncio.IncompleteReadError):
        pass
    finally:
        writer.close()


async def smoke_ui():
    from playwright.async_api import async_playwright
    async with AsyncExitStack() as stack:
        stack.enter_context(patch.dict(os.environ,{'PAGEVM_OFFICE':'0'}))
        root=stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.object(desk,'HOME',Path(root)))
        board=desk.Workbench()
        launches=[]
        keys=bytearray()
        paint=asyncio.Event()
        paint.set()
        fake=await stack.enter_async_context(await asyncio.start_server(lambda r,w:peer(r,w,keys,paint),'127.0.0.1',0))
        rfb_port=fake.sockets[0].getsockname()[1]
        async def view(ws):
            await desk.bridge.proxy(ws,rfb_port=rfb_port)
        key='b'*48
        sock=stack.enter_context(socket.socket())
        sock.bind(('127.0.0.1',0))
        outer_port=sock.getsockname()[1]
        stack.enter_context(patch.object(server,'PORT',outer_port))
        await stack.enter_async_context(serve(view,sock=sock,process_request=server.routes(key)))
        async def launch(name):
            launches.append(name)
            board.live[name]=SimpleNamespace(wait=asyncio.Event().wait,returncode=0)
            return rfb_port
        stack.enter_context(patch.object(board,'launch',launch))
        await board.open(stack)
        await stack.enter_async_context(await asyncio.start_server(ui,'127.0.0.1',8080))
        pw=await stack.enter_async_context(async_playwright())
        browser=await pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM'),args=[
            '--proxy-server=http://127.0.0.1:9',
            f'--proxy-bypass-list=<-loopback>;127.0.0.1:8080;127.0.0.1:8079;127.0.0.1:{outer_port}'])
        stack.push_async_callback(browser.close)
        page=await browser.new_page(viewport={'width':1200,'height':756})
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        await page.goto('http://127.0.0.1:8080/writer')
        child=page.frame_locator('iframe')
        await child.locator('#optional').wait_for()
        assert await child.locator('[data-app=writer]').first.is_hidden()
        assert not launches
        await page.goto('http://127.0.0.1:8080/browser')
        await child.locator('#surface canvas').wait_for(timeout=9000)
        await child.locator('#status').filter(has_text='Ekran połączony').wait_for(timeout=9000)
        assert await child.locator('#surface canvas').evaluate('el=>el.width===600 && el.height===360 && el.getContext("2d").getImageData(25,25,1,1).data[0]>10')
        assert launches==['browser']
        await child.locator('#exit').click()
        await page.locator('iframe').wait_for(state='detached',timeout=3000)
        stack.enter_context(patch.object(desk,'office_ready',return_value=True))
        await page.goto('http://127.0.0.1:8080/writer')
        await child.locator('#status').filter(has_text='Ekran połączony').wait_for(timeout=9000)
        assert launches==['browser','writer']
        for action,keycode in [('open',0x6f),('save',0x73)]:
            await child.locator('#'+action).click()
            packet=b''.join(struct.pack('!BBHI',4,down,0,sym) for down,sym in
                         [(1,0xffe3),(1,keycode),(0,keycode),(0,0xffe3)])
            async with asyncio.timeout(3):
                while packet not in keys:
                    await asyncio.sleep(.02)
        paint.clear()
        await page.goto(f'http://127.0.0.1:{outer_port}/#{key}')
        await page.locator('#state[data-kind=ready]').wait_for(timeout=9000)
        await page.wait_for_function('document.querySelector("#viewer canvas")?.width===600')
        await page.locator('#boot').wait_for(state='visible',timeout=9000)
        await page.wait_for_function('document.querySelector("#viewer canvas").getContext("2d").getImageData(25,25,1,1).data[0]===255')
        await page.wait_for_timeout(600)
        assert await page.locator('#boot').is_visible()
        paint.set()
        await page.locator('#boot').wait_for(state='hidden',timeout=9000)
        assert not errors,errors
        print('Both noVNC viewers, synthetic RFB, white-to-color, browser-only gate, close and Open/Save key events OK')


if __name__=='__main__':
    asyncio.run(smoke_ui())
