"""Loopback-only PageVM workbench, with a separate Tiger display per application."""
import asyncio
import ctypes as C
from contextlib import suppress
from pathlib import Path
import json
import os
import secrets
import shutil
import signal
from urllib.parse import urlsplit

from websockets.asyncio.server import serve
import bridge

HERE = Path(__file__).resolve().parent
HOME = Path.home()
OFFICE = '/usr/lib/libreoffice/program/soffice'
CHROME = '/usr/lib/chromium/chromium'
HOST = '127.0.0.1:8079'
ORIGIN = 'http://' + HOST
SITE = 'http://127.0.0.1:8080'
APPS = {'writer': (98, 5902, 'tekst.odt'), 'calc': (97, 5903, 'arkusz.ods'),
        'browser': (96, 5904, None)}
WIDTH, HEIGHT = 1200, 692


def office_ready():
    return os.environ.get('PAGEVM_OFFICE','0') == '1' and os.access(OFFICE, os.X_OK)


def enabled(name):
    return name == 'browser' or (name in ('writer','calc') and office_ready())



def preferences(profile):
    target = profile / 'Default/Preferences'
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_text(json.dumps({
            'download': {'default_directory': str(HOME/'Downloads'), 'prompt_for_download': False},
            'credentials_enable_service': False, 'profile': {'password_manager_enabled': False},
            'browser': {'check_default_browser': False}}))
    # A private volume is owned by a single desktop instance. The container hostname
    # changes after recreation. Remove only Chromium's old, non-portable IPC links.
    for name in ('SingletonCookie', 'SingletonSocket', 'SingletonLock'):
        stale = profile / name
        if stale.is_symlink():
            stale.unlink()


def configure_office(profile):
    user = profile / 'user'
    user.mkdir(parents=True, exist_ok=True)
    # This profile belongs to a single application on a single desktop.
    # Called under Workbench.lock only after its previous process exited.
    # An old container hostname can otherwise trigger an invisible startup dialog.
    (profile / '.lock').unlink(missing_ok=True)
    cfg = user / 'registrymodifications.xcu'
    if not cfg.exists():
        cfg.write_text('''<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="ShowTipOfTheDay" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Help"><prop oor:name="ShowBasicHelp" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item>
<item oor:path="/org.openoffice.Setup/Office"><prop oor:name="ooSetupInstCompleted" oor:op="fuse"><value>true</value></prop></item>
</oor:items>''')


def launch_command(name):
    if not enabled(name):
        raise ValueError('Niedostępna aplikacja')
    _, _, document = APPS[name]
    if document:
        profile = HOME / '.config' / ('pagevm-' + name)
        configure_office(profile)
        target = HOME / 'Downloads' / document
        if target.is_symlink() or not target.is_file():
            raise ValueError('Brak pliku startowego')
        (target.parent / ('.~lock.' + target.name + '#')).unlink(missing_ok=True)
        return [OFFICE, '-env:UserInstallation=' + profile.as_uri(), '--norestore', '--nologo',
                '--nofirststartwizard', '--' + name, str(target)]
    profile = HOME / '.config/inner'
    existing = (profile / 'Default/Sessions').is_dir()
    preferences(profile)
    args = [CHROME, '--disable-gpu', '--no-first-run', '--no-default-browser-check',
            '--disable-extensions', '--disable-default-apps', '--disable-component-update',
            '--disable-background-networking', '--disable-sync','--disable-breakpad',
            '--disable-session-crashed-bubble', '--password-store=basic', '--ozone-platform=x11',
            '--disable-quic','--proxy-server=http://gateway:3128', '--proxy-bypass-list=<-loopback>',
            '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
            '--window-position=0,0', f'--window-size={WIDTH},{HEIGHT}', '--force-device-scale-factor=1',
            '--disk-cache-size=33554432','--media-cache-size=16777216',
            '--user-data-dir=' + str(profile)]
    target = 'https://example.org/' if os.environ.get('PAGEVM_INTERNET','1')=='1' else 'about:blank'
    return args + (['--restore-last-session'] if existing else [target])


def fit_window(display):
    """Fit the first mapped application window on a private X display without a WM."""
    x = C.CDLL('libX11.so.6')
    x.XOpenDisplay.restype = C.c_void_p
    d = C.c_void_p(x.XOpenDisplay(display.encode()))
    if not d:
        return False
    ref = C.byref
    U, I = C.c_ulong, C.c_int
    try:
        root = x.XDefaultRootWindow(d)
        children = C.POINTER(U)()
        count = C.c_uint()
        parent, r = U(), U()
        if not x.XQueryTree(d, root, ref(r), ref(parent), ref(children), ref(count)):
            return False
        try:
            for i in reversed(range(count.value)):
                win = children[i]
                a = [I() for _ in range(6)]
                if not x.XGetGeometry(d, win, ref(r), *(ref(n) for n in a)):
                    continue
                if a[2].value < 500 or a[3].value < 300:
                    continue
                # XWindowAttributes has ABI-dependent padding. Inspect mapping through
                # XGetWindowAttributes with the layout used by Xlib's own public ABI.
                wa = Attributes()
                if not x.XGetWindowAttributes(d, win, ref(wa)) or wa.map_state != 2 or wa.override_redirect:
                    continue
                x.XMoveResizeWindow(d, win, 0, 0, WIDTH, HEIGHT)
                x.XRaiseWindow(d, win)
                x.XSync(d, 0)
                x.XSetInputFocus(d, win, 2, 0)
                x.XFlush(d)
                return True
            return False
        finally:
            if children:
                x.XFree(children)
    finally:
        x.XCloseDisplay(d)


class Attributes(C.Structure):
    _fields_ = ([(s, C.c_int) for s in ('x','y','width','height','border','depth')]
                + [('visual',C.c_void_p),('root',C.c_ulong)]
                + [(s,C.c_int) for s in ('kind','bit_gravity','win_gravity','backing_store')]
                + [('planes', C.c_ulong),('pixel', C.c_ulong),('save_under', C.c_int),
                   ('colormap', C.c_ulong),('installed', C.c_int),('map_state', C.c_int),
                   ('all_masks', C.c_long),('your_mask', C.c_long),('do_not_propagate', C.c_long),
                   ('override_redirect', C.c_int),('screen', C.c_void_p)])


async def fit(display, child):
    proc = await asyncio.create_subprocess_exec('python3', '-B', str(HERE/'desk.py'), display, str(child.pid))
    try:
        if await proc.wait() == 0:
            print('PageVM · okno X11 gotowe', display, flush=True)
    finally:
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.terminate()
            await proc.wait()


async def stop_process(p):
    if p.returncode is not None:
        return
    with suppress(ProcessLookupError):
        os.killpg(p.pid, signal.SIGTERM)
    try:
        await asyncio.wait_for(p.wait(), 12)
    except asyncio.TimeoutError:
        with suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL)
        await p.wait()


class Workbench:
    def __init__(self):
        self.live = {}
        self.lock = asyncio.Lock()
        self.token = secrets.token_hex(24)
        self.fits = {}
        self.displays = {}

    def prepare(self):
        for sub in ('Downloads', 'Wejscie'):
            (HOME / sub).mkdir(parents=True, exist_ok=True)
        if not office_ready():
            return
        for doc in ('tekst.odt', 'arkusz.ods'):
            target = HOME / 'Downloads' / doc
            if not target.exists() and not target.is_symlink():
                with (Path('/app/demo') / doc).open('rb') as src, target.open('xb') as dst:
                    shutil.copyfileobj(src, dst)

    async def launch(self, name):
        async with self.lock:
            if not enabled(name):
                raise ValueError('Niedostępna aplikacja')
            num, port, _ = APPS[name]
            display = ':' + str(num)
            env = dict(os.environ, DISPLAY=display, SAL_USE_VCLPLUGIN='gen', SAL_DISABLE_OPENCL='1',
                       SAL_DISABLESKIA='1', LANG='C.UTF-8')
            env.pop('PAGEVM_STATE_DIR', None)
            async def spawn(*args):
                return await asyncio.create_subprocess_exec(
                    *args, env=env, stdin=asyncio.subprocess.DEVNULL, start_new_session=True)
            x = self.displays.get(name)
            if not x or x.returncode is not None:
                x = await spawn('Xtigervnc', display, '-geometry', f'{WIDTH}x{HEIGHT}', '-depth','24',
                    '-rfbport',str(port), '-localhost=1','-UseIPv6=0','-SecurityTypes','None',
                    '-desktop','PageVM ' + name,'-nolisten','tcp','-noreset','-extension','GLX',
                    '-AcceptSetDesktopSize=0','-AcceptCutText=0','-SendCutText=0','-SendPrimary=0')
                self.displays[name] = x
                for _ in range(150):
                    if x.returncode is not None:
                        raise RuntimeError('X11 exited')
                    if Path(f'/tmp/.X11-unix/X{num}').exists():
                        check = await asyncio.create_subprocess_exec(
                            'xdpyinfo',env=env,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
                        if await check.wait() == 0:
                            break
                    await asyncio.sleep(.2)
                else:
                    raise RuntimeError('X11 wait')
            p = self.live.get(name)
            if not p or p.returncode is not None:
                self.live[name] = p = await spawn(*launch_command(name))
                self.fits[name] = asyncio.create_task(fit(display, p))
                print('PageVM · uruchomiono', name, p.pid, flush=True)
            return port

    async def close(self):
        for t in self.fits.values():
            t.cancel()
        await asyncio.gather(*self.fits.values(), return_exceptions=True)
        await asyncio.gather(*(stop_process(p) for p in self.live.values()))
        await asyncio.gather(*(stop_process(p) for p in self.displays.values()))

    def routes(self, conn, req):
        if req.headers.get_all('Host') != [HOST]:
            return conn.respond(403, 'Host')
        path = urlsplit(req.path).path
        if path == '/health':
            return conn.respond(200, 'PageVM Desktop')
        if path.startswith('/view/'):
            if req.headers.get_all('Origin') != [ORIGIN]:
                return conn.respond(403,'Origin')
            if not any(secrets.compare_digest(req.path, f'/view/{name}/{self.token}') for name in APPS if enabled(name)):
                return conn.respond(403,'Sesja')
            return None
        files = {'/':'desk.html', '/desk.mjs':'desk.mjs', '/novnc.mjs':'novnc.mjs'}
        if path not in files:
            return conn.respond(404,'PageVM')
        body = (HERE / files[path]).read_bytes()
        if path == '/':
            body = body.replace(b'@TOKEN@', self.token.encode())
            body = body.replace(b'@OFFICE@', b'1' if office_ready() else b'0')
            body = body.replace(b'@NETWORK@', b'1' if os.environ.get('PAGEVM_INTERNET','1')=='1' else b'0')
        r = conn.respond(200, '')
        r.body = body
        for h in ('Content-Length','Content-Type'):
            del r.headers[h]
        r.headers['Content-Length'] = str(len(body))
        r.headers['Content-Type'] = 'text/html; charset=utf-8' if path == '/' else 'text/javascript'
        r.headers['Content-Security-Policy'] = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
            "img-src 'self' data: blob:; connect-src ws://127.0.0.1:8079; frame-ancestors http://127.0.0.1:8080; "
            "form-action 'none'; base-uri 'none'")
        r.headers['Cache-Control'] = 'no-store'
        r.headers['Referrer-Policy'] = 'no-referrer'
        r.headers['X-Content-Type-Options'] = 'nosniff'
        return r

    async def connect(self, ws):
        name = ws.request.path.split('/')[2]
        try:
            port = await self.launch(name)
        except (OSError,ValueError,RuntimeError) as e:
            print('PageVM · start nieudany', name, type(e).__name__, flush=True)
            await ws.close(1011,'Start failed')
            return
        # A client can switch tabs without terminating the application. When
        # the user quits the application itself don't leave a blank X screen.
        relay = asyncio.create_task(bridge.proxy(ws, rfb_port=port))
        exited = asyncio.create_task(self.live[name].wait())
        try:
            await asyncio.wait((relay, exited), return_when=asyncio.FIRST_COMPLETED)
            if exited.done():
                await ws.close(1000, 'Window closed')
            if relay.done():
                await relay
        finally:
            for task in (relay, exited):
                task.cancel()
            await asyncio.gather(relay, exited, return_exceptions=True)

    async def open(self, stack):
        self.prepare()
        stack.push_async_callback(self.close)
        await stack.enter_async_context(serve(self.connect, '127.0.0.1', 8079, process_request=self.routes,
            compression=None,max_size=65536,close_timeout=2,server_header=None))
        return ORIGIN+'/'


if __name__ == '__main__':
    import sys
    import time
    for _ in range(200):
        if not Path('/proc', sys.argv[2]).exists():
            break
        if fit_window(sys.argv[1]):
            raise SystemExit(0)
        time.sleep(.65)
    raise SystemExit(1)
