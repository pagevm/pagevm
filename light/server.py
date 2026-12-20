"""PageVM Light. Local single-viewer bridge. No third-party dependencies."""
import argparse, datetime as dt, json, os, queue, secrets, socket, sys, tempfile
import threading, time, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import portable

ROOT=Path(__file__).resolve().parent
VERSION='0.17.0-dev.4'
D=Path(os.environ.get('PAGEVM_HOME',str(Path.home()/'.pagevm'/'light')))
APPS=('sheet','notes','chart','terminal','timer','reader')
OPS=('open','install','sum','plot','note','speak','demo','list','help','snapshot','import','command','set_csv','rows')
LIMIT=2*1024*1024+8192
DISCOVER={'version':VERSION,'scope':'scope://pagevm.com/pagevm/light/local',
          'service':'service://pagevm.com/pagevm/light/local/actions','maxSteps':12,
          'apps':APPS,'operations':OPS,'maxContentBytes':1048576,
          'execution':'browser','shell':'restricted DSL','credentials':'none'}
DEMO={'steps':[{'op':'open','app':'sheet'},{'op':'sum'},{'op':'plot'},{'op':'note'},{'op':'speak'}]}

def page(internal=False,office=False,bridge=True,seed=None,task_key=None):
    p=ROOT/'ui'
    doc=(p/'index.html').read_text(encoding='utf-8')
    config=json.dumps(dict(internal=internal,office=office,bridge=bridge and not internal,**DISCOVER))
    if seed is not None:
        if internal or bridge:raise ValueError('Pakiety inicjują wyłącznie samodzielny HTML.')
        config=json.dumps(dict(json.loads(config),seed=seed)).replace('<','\\u003c')
    app=(p/'app.js').read_text(encoding='utf-8')
    if task_key and internal:
        config=json.dumps(dict(json.loads(config),taskKey=task_key))
        app+='\n;'+(p/'tasks.js').read_text(encoding='utf-8')
    return (doc.replace('/*CSS*/',(p/'style.css').read_text(encoding='utf-8'))
       .replace('/*CONFIG*/',config).replace('/*ENGINE*/',(p/'engine.js').read_text(encoding='utf-8'))
       .replace('/*APP*/',app)).encode()

def validate(plan):
    if not isinstance(plan,dict) or set(plan)!={'steps'} or not isinstance(plan['steps'],list) or not 1<=len(plan['steps'])<=12:
        raise ValueError('Plan wymaga 1–12 kroków.')
    for s in plan['steps']:
        if not isinstance(s,dict) or s.get('op') not in OPS:raise ValueError('Nieznana operacja')
        op=s['op']
        key={'open':'app','install':'app','import':'package','command':'text','set_csv':'text'}.get(op)
        if set(s)!=(set(['op',key]) if key else {'op'}):raise ValueError('Niezgodne pola kroku')
        if key=='app' and (not isinstance(s[key],str) or (s[key] not in APPS and not (op=='open' and s[key].startswith('p-') and len(s[key])==66))):raise ValueError('Nieznana aplikacja')
        if key=='text' and (not isinstance(s[key],str) or not 0<len(s[key])<=(200000 if op=='set_csv' else 4000)):raise ValueError('Błędna długość tekstu')
        if key=='package':portable.encode_package(s[key])
    return plan

def schema():
    return {'openapi':'3.1.0','info':{'title':'PageVM Light','version':VERSION},
      'servers':[{'url':'/v1'}],
      'components':{'securitySchemes':{'session':{'type':'http','scheme':'bearer'}}},
      'security':[{'session':[]}], 'paths':{
        '/capabilities':{'get':{'responses':{'200':{'description':'Lista obsługiwanych operacji'}}}},
        '/run':{'post':{'requestBody':{'required':True,'content':{'application/json':{'example':DEMO,
          'schema':{'type':'object','required':['steps'],'additionalProperties':False,'properties':{'steps':{'type':'array','minItems':1,'maxItems':12,
          'items':{'type':'object','required':['op'],'properties':{'op':{'type':'string','enum':list(OPS)},'app':{'type':'string'},'text':{'type':'string'},'package':{'type':'object'}}}}}}}}},
          'responses':{'200':{'description':'Wynik wykonania w przeglądarce'},'400':{'description':'Niepoprawny plan'},'409':{'description':'Nie ma widza lub jest zajęty'},'504':{'description':'Brak potwierdzenia. Zweryfikuj stan przed kolejną próbą.'}}}}}}

class Bridge:
    def __init__(self):
        self.lock=threading.Condition()
        self.ticket=None
        self.viewer=''
        self.last=0

    def next(self,client):
        if not isinstance(client,str) or not 8<=len(client)<=80:return 400,{}
        with self.lock:
            if self.viewer and self.viewer!=client and time.monotonic()-self.last<6:return 409,{}
            known=self.viewer==client
            self.viewer=client
            self.last=time.monotonic()
            if known and not self.ticket:
                # First request registers instantly. Wake subsequent polls on submit.
                self.lock.wait_for(lambda:self.ticket is not None,timeout=3.0)
                if self.viewer!=client:return 409,{}
                self.last=time.monotonic()
            t=self.ticket
            if t and not t['sent']:
                t['sent']=True
                return 200,{'id':t['id'],'plan':t['plan']}
            return 200,{}
    def run(self,plan):
        with self.lock:
            if self.ticket or time.monotonic()-self.last>6 or not self.viewer:
                return 409,{'error':'Otwórz aktywną kartę z linku startowego. Jeśli trwa zadanie, poczekaj.'}
            t=self.ticket={'id':secrets.token_hex(16),'sent':False,'plan':plan,'q':queue.Queue(1)}
            self.lock.notify_all()
        try:return 200,t['q'].get(timeout=18)
        except queue.Empty:return 504,{'error':'Brak potwierdzenia. Sprawdź kartę przed ponowieniem.','delivered':t['sent']}
        finally:
            with self.lock:self.ticket=None
    def ack(self,p):
        with self.lock:
            t=self.ticket
            if not t or p.get('id')!=t['id'] or p.get('client')!=self.viewer or not t['sent'] or t['q'].full():return 409,{}
            if not isinstance(p.get('result'),dict):return 400,{}
            t['q'].put_nowait(p['result'])
            return 200,{'ok':True}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def setup(self):
        super().setup()
        self.connection.settimeout(24)
    def reply(self,status,data):
        html=isinstance(data,bytes)
        raw=data if html else json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf-8','backslashreplace')
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','no-store')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'"+(" 'self' 'wasm-unsafe-eval'" if getattr(self.server,'automation',False) else '')+"; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-src 'self' blob: http://127.0.0.1:8079; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(raw)
    def allowed(self):
        s=self.server
        host='127.0.0.1:'+str(s.server_port)
        return (self.headers.get_all('Host')==[host] and self.headers.get_all('Origin') in (None,['http://'+host])
        and self.headers.get('Sec-Fetch-Site') in (None,'none','same-origin'))
    def permit(self):
        return not self.server.internal and self.allowed() and secrets.compare_digest(
            self.headers.get('Authorization','').encode('latin-1'),('Bearer '+self.server.key).encode())
    def route_asset(self,filename):
        # Expose only fixed filenames to the loopback kiosk. No shared accounts or remote URL.
        if not self.allowed():return self.reply(403,{})
        allowed=('session.mjs','autonomy.mjs','speech.mjs','grammar.json','demo-audit.wav',
                 'demo-office.wav','demo-mixed.wav','demo-total.wav','demo-deny.wav','route.onnx','route.json','router.mjs','ort.wasm.min.mjs',
                 'ort-wasm-simd-threaded.wasm','ort-wasm-simd-threaded.mjs')
        if filename not in allowed:return self.reply(404,{})
        folder=ROOT.parent/'local'
        if filename.startswith('ort-') or filename.startswith('ort.'):
            folder=Path(os.environ.get("PAGEVM_ORT_DIR",folder))
        path=folder/filename
        if not path.is_file() or path.is_symlink():return self.reply(404,{})
        types={'.wav':'audio/wav','.wasm':'application/wasm','.mjs':'text/javascript','.json':'application/json','.onnx':'application/octet-stream'}
        self.send_response(200)
        self.send_header('Content-Type',types[path.suffix])
        self.send_header('Content-Length',str(path.stat().st_size))
        self.send_header('Cache-Control','private, no-store')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        import shutil
        with path.open('rb') as f:shutil.copyfileobj(f,self.wfile,128*1024)
    def do_GET(self):
        if self.path.startswith('/slm/') and getattr(self.server,'automation',False):
            return self.route_asset(self.path[5:])
        if self.path.startswith('/task/') and getattr(self.server,'automation',False):
            from runner.kiosk import dispatch
            return dispatch(self)
        if not self.allowed():return self.reply(403,{})
        if self.path=='/':return self.reply(200,self.server.page)
        if self.path=='/health':return self.reply(200,{'ok':True})
        if self.path=='/v1/openapi.json' and not self.server.internal:return self.reply(200,schema())
        if self.path=='/v1/capabilities' and self.permit():return self.reply(200,dict(DISCOVER,connected=time.monotonic()-self.server.bridge.last<6))
        return self.reply(403,{})
    def do_POST(self):
        if self.path.startswith('/task/') and getattr(self.server,'automation',False):
            from runner.kiosk import dispatch
            return dispatch(self)
        if not self.permit():return self.reply(403,{})
        if self.headers.get_content_type()!='application/json' or self.headers.get_all('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:return self.reply(400,{})
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=LIMIT:return self.reply(413,{})
            def unique(items):
                data=dict(items)
                if len(data)!=len(items):raise ValueError('Powtórzony klucz')
                return data
            def reject(x):raise ValueError('Liczba poza zakresem')
            p=json.loads(self.rfile.read(n).decode(),object_pairs_hook=unique,parse_constant=reject)
            if not isinstance(p,dict):raise ValueError('Oczekiwano obiektu JSON')
            b=self.server.bridge
            if self.path=='/v1/run':r=b.run(validate(p))
            elif self.path=='/v1/next':r=b.next(p.get('client'))
            elif self.path=='/v1/ack':r=b.ack(p)
            else:return self.reply(404,{})
            return self.reply(*r)
        except (ValueError,TypeError,OverflowError,RecursionError):return self.reply(400,{'error':'Odrzucono nieprawidłowe dane lub usługę.'})

def serve(port=8765,internal=False,open_tab=True):
    if not 1024<=port<=65535:raise ValueError('Błędny port')
    site=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    site.internal=internal
    site.key=secrets.token_urlsafe(32)
    site.bridge=Bridge()
    site.automation=internal and os.getenv('PAGEVM_AUTO')=='1'
    site.page=page(internal,os.getenv('PAGEVM_OFFICE')=='1',task_key=site.key if site.automation else None)
    path=D/f'bridge-{port}.json'
    if not internal:
        D.mkdir(mode=0o700,parents=True,exist_ok=True)
        if os.name=='posix' and (D.stat().st_uid!=os.getuid() or D.stat().st_mode&0o077):raise ValueError('Katalog PAGEVM_HOME musi być prywatny (chmod 700).')
        fd,tmp=tempfile.mkstemp(dir=D)
        with os.fdopen(fd,'w') as f:json.dump({'token':site.key,'port':port},f)
        os.replace(tmp,path)
        url=f'http://127.0.0.1:{port}/#{site.key}'
        print('Prywatny adres sesji (zachowaj dla siebie)',url,flush=True)
        if open_tab:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    try:site.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        if not internal and path.exists() and json.loads(path.read_text()).get('token')==site.key:path.unlink()
        site.server_close()

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--internal',action='store_true')
    a.add_argument('--port',type=int,default=8765)
    a.add_argument('--no-browser',action='store_true')
    opts=a.parse_args()
    serve(opts.port,opts.internal,not opts.no_browser)
