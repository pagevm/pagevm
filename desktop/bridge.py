"""Loopback noVNC viewer. Desktop mode forwards only to its own VNC port."""
import asyncio
import os
from pathlib import Path
from urllib.parse import urlsplit

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

ROOT = Path(__file__).resolve().parent
NOVNC = ROOT / 'node_modules/@novnc/novnc'
if not NOVNC.exists(): NOVNC = ROOT / 'vendor/novnc'


def routes(port):
    hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}

    def request(conn, req):
        host = req.headers.get('Host')
        if host not in hosts:
            return conn.respond(403, 'Invalid Host')
        path = urlsplit(req.path).path
        if path == '/websockify':
            if req.headers.get('Origin') != 'http://' + host:
                return conn.respond(403, 'Invalid origin')
            return None
        if path in ('/viewer.mjs', '/viewer.css', '/vnc.html', '/'):
            target = ROOT / (path[1:] or 'vnc.html')
        elif path.startswith('/novnc/'):
            target = (NOVNC / path[len('/novnc/'):]).resolve()
            if not target.is_relative_to(NOVNC.resolve()) or target.suffix != '.js':
                return conn.respond(404, 'Unknown asset')
        else:
            return conn.respond(404, 'Not found')
        if not target.is_file():
            return conn.respond(404, 'Asset missing. Run npm ci in desktop first.')
        response = conn.respond(200, '')
        response.body = target.read_bytes()
        del response.headers['Content-Type']
        del response.headers['Content-Length']
        response.headers['Content-Type'] = {
            '.css': 'text/css', '.html': 'text/html; charset=utf-8'
        }.get(target.suffix, 'text/javascript')
        response.headers['Content-Length'] = str(len(response.body))
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; form-action 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            f"connect-src ws://{host}; frame-ancestors http://127.0.0.1:8080 http://localhost:8080")
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    return request


async def proxy(ws, *, rfb_port=None):
    target = rfb_port if rfb_port is not None else int(os.environ['RFB_PORT'])
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', target), 5)
    except (TimeoutError, OSError):
        await ws.close(1011, 'Local RFB unavailable')
        return
    try:
        greeting = await asyncio.wait_for(reader.readexactly(12), 5)
        if not (greeting.startswith(b'RFB ') and greeting.endswith(b'\n')):
            raise ValueError('Listener is not RFB')
        await ws.send(greeting)
    except (TimeoutError, EOFError, ValueError, ConnectionClosed, OSError):
        writer.close()
        await writer.wait_closed()
        await ws.close(1011, 'RFB handshake unavailable')
        return

    async def stream_to_ws():
        while data := await reader.read(65536):
            await ws.send(data)

    async def stream_from_ws():
        async for message in ws:
            if not isinstance(message, bytes):
                return
            writer.write(message)
            await writer.drain()

    tasks = [asyncio.create_task(fn()) for fn in (stream_to_ws, stream_from_ws)]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except (ConnectionClosed, ConnectionError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        writer.close()
        await writer.wait_closed()


def gateway(handler, port=6081, bind='127.0.0.1'):
    if not (NOVNC / 'core/rfb.js').is_file():
        raise FileNotFoundError('Install noVNC in desktop with npm ci')
    return serve(handler, bind, port, process_request=routes(port), compression=None,
                 max_size=65536, close_timeout=1, server_header=None)


async def main():
    async with gateway(proxy, int(os.environ['VIEWER_PORT']), '0.0.0.0'):
        await asyncio.Event().wait()


if __name__ == '__main__':
    asyncio.run(main())
