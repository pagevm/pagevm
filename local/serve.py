#!/usr/bin/env python3
"""PageVM Local – narrow loopback static server. Optional vendor/ mirror."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import argparse, json, os, shutil, webbrowser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
SHELL = {
 'route.onnx':'application/octet-stream','route.json':'application/json',
 'ORT-LICENSE.txt':'text/plain','ORT-NOTICES.txt':'text/plain',
 'route-ui.mjs':'text/javascript','router.mjs':'text/javascript',
 'ort.wasm.min.mjs':'text/javascript','ort-wasm-simd-threaded.wasm':'application/wasm',
 'ort-wasm-simd-threaded.mjs':'text/javascript',
 'index.html':'text/html; charset=utf-8','app.css':'text/css; charset=utf-8',
 'app.js':'text/javascript; charset=utf-8','uno.js':'text/javascript; charset=utf-8',
 'sw.js':'text/javascript; charset=utf-8','notices.txt':'text/plain; charset=utf-8',
 'assets.json':'application/json','manifest.webmanifest':'application/manifest+json',
 'mark.svg':'image/svg+xml',
 'autonomy.mjs':'text/javascript','session.mjs':'text/javascript',
 'speech.mjs':'text/javascript','grammar.json':'application/json',
 'VOICE-NOTICES.txt':'text/plain; charset=utf-8',
 **{f'demo-{name}.wav':'audio/wav' for name in ('office','audit','mixed','deny','total')},
}
BUNDLED = ROOT.parent/'plesk/httpdocs/local/vendor'
VOICE = {'vosk.js':'text/javascript','pl-0.22.tar.gz':'application/gzip'}

def voice_dir(vendor=None):
    candidates = [Path(os.environ['PAGEVM_VOICE_VENDOR'])] if os.environ.get('PAGEVM_VOICE_VENDOR') else []
    if vendor is not None:candidates.append(Path(vendor))
    for folder in candidates+[ROOT/'vendor',BUNDLED]:
        if all((folder/name).is_file() and not (folder/name).is_symlink() for name in VOICE):
            return folder.resolve()
    return BUNDLED

MANIFEST = json.loads((ROOT/'assets.json').read_text(encoding='utf-8'))
ASSETS = {a['name']:a for a in MANIFEST}

class Static(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        if self.headers.get_all('Host')!=[f'127.0.0.1:{self.server.server_port}']:
            return self.send_error(403)
        target=urlsplit(self.path)
        if target.scheme or target.netloc:return self.send_error(400)
        p=target.path
        if p in ('/','/local'):
            self.send_response(308)
            self.send_header('Location','/local/'+('?' + target.query if target.query else ''))
            self.end_headers();return
        if not p.startswith('/local/'):return self.send_error(404)
        key=p[7:] or 'index.html'
        data=None
        if key in SHELL:
            src,typ=ROOT/key,SHELL[key]
        elif key.startswith('vendor/'):
            name=key[7:]
            base=self.server.vendor
            if name=='ready.json' and all((base/k).is_file() and (base/k).stat().st_size==v['bytes'] for k,v in ASSETS.items()):
                data=json.dumps({'sha256':MANIFEST[0]['sha256']}).encode()
                typ='application/json'
            elif name in VOICE:
                src,typ=self.server.voice/name,VOICE[name]
            elif name in ASSETS:
                src,typ=base/name,ASSETS[name]['mime']
            else:return self.send_error(404)
        else:return self.send_error(404)
        if data is None and (not src.is_file() or src.is_symlink()):return self.send_error(404)
        self.send_response(200)
        for k,v in [('Content-Type',typ),('Cross-Origin-Opener-Policy','same-origin'),
                    ('Cross-Origin-Embedder-Policy','require-corp'),('Cross-Origin-Resource-Policy','same-origin'),
                    ('Cache-Control','no-store'),('Referrer-Policy','no-referrer'),
                    ('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY')]:
            self.send_header(k,v)
        self.send_header('Content-Length',str(len(data) if data is not None else src.stat().st_size))
        self.end_headers()
        if self.command!='HEAD':
            try:
                if data is not None:self.wfile.write(data)
                else:
                    with src.open('rb') as f:shutil.copyfileobj(f,self.wfile,128*1024)
            except (BrokenPipeError,ConnectionResetError):pass
    do_HEAD=do_GET

def create(port,vendor=None):
    srv=ThreadingHTTPServer(('127.0.0.1',port),Static)
    srv.voice=voice_dir(vendor)
    local=ROOT/'vendor'
    srv.vendor=Path(vendor or (local if (local/'ready.json').is_file() else BUNDLED)).resolve()
    return srv

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8778)
    parser.add_argument('--vendor',type=Path)
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--export',type=Path,metavar='KATALOG',help='Utwórz nowy folder local/ w katalogu docelowym, strona i mowa offline bez kopii silnika biurowego.')
    args=parser.parse_args()
    if args.export:
        if args.vendor:parser.error('Dołącz silnik osobnym poleceniem fetch.py po eksporcie.')
        target=args.export/'local'
        if target.exists() or target.is_symlink():parser.error('Wybierz nową lokalizację. Katalog local już istnieje.')
        for name in SHELL:
            src=ROOT/name
            if not src.is_file() or src.is_symlink():parser.error('Brak pliku '+name)
        voice=voice_dir()
        if not all((voice/n).is_file() and not (voice/n).is_symlink() for n in VOICE):
            parser.error('Brak plików Vosk w paczce. Ustaw PAGEVM_VOICE_VENDOR lub rozpakuj pełny ZIP.')
        (target/'vendor').mkdir(parents=True)
        for name in VOICE:
            shutil.copyfile(voice/name,target/'vendor'/name)
        for name in SHELL:
            shutil.copyfile(ROOT/name,target/name)
        print(target.resolve())
        raise SystemExit(0)
    with create(args.port,args.vendor) as srv:
        url=f'http://127.0.0.1:{srv.server_port}/local/'
        print(url,flush=True)
        if not args.no_browser:webbrowser.open(url)
        try:srv.serve_forever()
        except KeyboardInterrupt:pass
