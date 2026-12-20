"""PageVM light desktop. Only the local, authenticated noVNC port is published."""
import asyncio, http.client, os, secrets, signal
from contextlib import AsyncExitStack, suppress
from pathlib import Path
from urllib.parse import urlsplit
from websockets.asyncio.server import serve
import bridge
import desk


HERE=Path(__file__).resolve().parent
TMP=Path('/tmp')
HOME=Path.home()
PORT=int(os.environ.get('PAGEVM_PORT','6083'))

def routes(key):
    hosts={f'127.0.0.1:{PORT}',f'localhost:{PORT}'}
    upstream=bridge.routes(PORT)
    def respond(conn,req):
        path=urlsplit(req.path).path
        if path=='/health' and req.headers.get_all('Host')==['127.0.0.1:6083']:
            return conn.respond(200,'PageVM Tiger')
        if len(req.headers.get_all('Host'))!=1 or req.headers['Host'] not in hosts:
            return conn.respond(403,'Host')
        if path.startswith('/rfb/'):
            if req.headers.get_all('Origin')!=['http://'+req.headers['Host']] or not secrets.compare_digest(req.path,'/rfb/'+key):
                return conn.respond(403,'Nieprawidłowa sesja.')
            return None
        if path.startswith('/novnc/'):
            return bundled(upstream(conn, req), path)
        if path not in ('/','/vnc.html','/tiger.mjs'):return conn.respond(404,'Unknown route')
        file=HERE/('tiger.mjs' if path.endswith('.mjs') else 'viewer.html')
        r=conn.respond(200,'')
        r.body=file.read_bytes()
        del r.headers['Content-Length']
        del r.headers['Content-Type']
        r.headers['Content-Length']=str(len(r.body))
        r.headers['Content-Type']='text/javascript' if path.endswith('.mjs') else 'text/html; charset=utf-8'
        r.headers['Content-Security-Policy']=("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self' data: blob:; "
            f"connect-src ws://{req.headers['Host']}; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        r.headers['Referrer-Policy']='no-referrer'
        r.headers['Cache-Control']='no-store'
        r.headers['X-Content-Type-Options']='nosniff'
        return r
    return respond

def bundled(response, path):
    """Return one ESM instead of a burst of connections through slow relays."""
    if path == '/novnc/core/rfb.js' and response and response.status_code == 200:
        response.body = (HERE / 'novnc.mjs').read_bytes()
        del response.headers['Content-Length']
        response.headers['Content-Length'] = str(len(response.body))
    return response

async def end(child):
    if child.returncode is not None:return
    with suppress(ProcessLookupError):child.terminate()
    try:await asyncio.wait_for(child.wait(),6)
    except asyncio.TimeoutError:
        with suppress(ProcessLookupError):child.kill()
        await child.wait()

async def start(stack,*cmd):
    child=await asyncio.create_subprocess_exec(*cmd,stdin=asyncio.subprocess.DEVNULL)
    stack.push_async_callback(end,child)
    return child

def app_ready():
    c=http.client.HTTPConnection('127.0.0.1',8080,timeout=2)
    try:
        c.request('GET','/health')
        r=c.getresponse()
        return r.status==200 and bool(r.read(2*1024*1024))
    except (OSError,http.client.HTTPException):
        return False
    finally:
        c.close()


async def ui(stack):
    state=HOME/'Stan'
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    child=await start(stack,'python3','-u','-B','/app/light/server.py','--internal','--port','8080')
    for _ in range(100):
        if child.returncode is not None:
            raise RuntimeError('Aplikacja PageVM zakończyła pracę.')
        if await asyncio.to_thread(app_ready):
            return child
        await asyncio.sleep(.2)
    raise RuntimeError('Brak odpowiedzi aplikacji PageVM na porcie 8080.')


async def desktop(stack):
    (TMP/'.X11-unix').mkdir(exist_ok=True,mode=0o700)
    for sub in ('Downloads','Wejscie','.config/chromium/Default'):
        (HOME/sub).mkdir(parents=True,exist_ok=True)
    desk.preferences(HOME/'.config/chromium')
    await desk.Workbench().open(stack)
    startpage = desk.SITE + '/'
    x=await start(stack,'Xtigervnc',':99','-geometry','1200x756','-depth','24','-rfbport','5901',
        '-localhost=1','-UseIPv6=0','-SecurityTypes','None','-desktop','PageVM Light',
        '-nolisten','tcp','-noreset','-extension','GLX','-AcceptSetDesktopSize=0',
        '-AcceptCutText=0','-SendCutText=0','-SendPrimary=0')
    for _ in range(120):
        if x.returncode is not None:raise RuntimeError('TigerVNC zakończył pracę.')
        if (TMP/'.X11-unix/X99').exists():
            test=await asyncio.create_subprocess_exec('xdpyinfo',stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
            if await test.wait()==0:break
        await asyncio.sleep(.2)
    else:raise RuntimeError('Serwer X nie jest gotowy.')
    # This Chromium is restricted to the local container and PageVM loopback.
    flags=['--disable-background-networking',
           '--disable-extensions','--disable-sync','--disable-component-update','--disable-default-apps',
           '--no-first-run','--disable-session-crashed-bubble','--no-default-browser-check','--disable-breakpad',
           '--disable-features=Translate,MediaRouter,OptimizationHints','--password-store=basic',
           '--proxy-server=http://127.0.0.1:9','--proxy-bypass-list=<-loopback>;127.0.0.1:8080;127.0.0.1:8079',
           '--window-position=0,0','--window-size=1200,756','--force-device-scale-factor=1',
           '--user-data-dir='+str(HOME/'.config/chromium'),'--ozone-platform=x11',
           '--lang=pl','--kiosk','--noerrdialogs']
    flags+=['--disable-gpu','--disk-cache-size=16777216','--media-cache-size=8388608']
    chrome=await start(stack,'/usr/lib/chromium/chromium',*flags,startpage)
    return x,chrome

async def main():
    if os.getuid()==0 or not 1024<=PORT<=65535:raise RuntimeError('Sprawdź UID i port.')
    os.umask(0o077)
    key=secrets.token_hex(24)
    done=asyncio.Event()
    for sig in (signal.SIGINT,signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig,done.set)
    busy=asyncio.Lock()
    async def proxy(ws):
        if busy.locked():return await ws.close(1013,'One viewer at a time')
        async with busy:await bridge.proxy(ws,rfb_port=5901)
    async with AsyncExitStack() as stack:
        print('PageVM · start aplikacji i serwera X11')
        app=await ui(stack)
        x,c=await desktop(stack)
        await stack.enter_async_context(serve(proxy,'0.0.0.0',6083,process_request=routes(key),compression=None,
                                               max_size=65536,close_timeout=2,server_header=None))
        (TMP/'running').write_text(f'{app.pid} {x.pid} {c.pid}')
        (TMP/'session.key').unlink(missing_ok=True)
        with open(os.open(TMP/'session.key',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:f.write(key)
        print('PageVM · aktywny most RFB na 6083')
        tasks=[asyncio.create_task(fn()) for fn in (done.wait,app.wait,x.wait,c.wait)]
        await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        for t in tasks:t.cancel()
        if not done.is_set():raise RuntimeError('Serwer, Chromium lub TigerVNC zakończył pracę.')
if __name__=='__main__':asyncio.run(main())
