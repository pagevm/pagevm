"""Local multi-application workflow. No arbitrary commands, URLs or document macros."""
import argparse, csv, datetime, hashlib, io, json, os, re, secrets, sys, tempfile
import threading, time, zipfile
from pathlib import Path
if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runner import office_uno, web_ocr, voice, tui
HERE=Path(__file__).resolve().parent
SAMPLE=HERE.parent/'examples/uruchom-raport.wav'
SHEET=HERE.parent/'examples/projekt.csv'
AREA=Path.home()/'Stan'/'jobs'
FILES=('terminal.txt','total.png','ledger.ods','report.odt','report.pdf','result.wav')
SCHEMA='pagevm.task/1'
WORKFLOWS={
    'report':('pty','web','uno','tts'),
    'audit':('pty','web','tts'),
    'documents':('pty','uno','tts'),
    'total':('pty','tts')
}
OUTPUTS={'pty':('terminal.txt',),'web':('total.png',),'uno':office_uno.OUTPUTS,'tts':('result.wav',)}
def plan(workflow,voice_enabled=False):
    if workflow not in WORKFLOWS:raise ValueError('Nieznany plan.')
    if voice_enabled and workflow!='report':raise ValueError('Polecenie głosowe dotyczy pełnego raportu.')
    sequence=WORKFLOWS[workflow]
    return dict(schema=SCHEMA,workflow=workflow,steps=(['voice'] if voice_enabled else [])+list(sequence),
        files=[name for key in sequence for name in OUTPUTS[key]])


def validate(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=2000:raise ValueError('Wymagany arkusz z 1–2000 wierszami.')
    data=[[k,v] for k,v in tui._validate(rows)]
    web_ocr._csv(data,sum(v for _,v in data))
    return data

def parse_csv(raw):
    if len(raw)>600000:raise ValueError('Przekroczono limit wejścia.')
    text=raw.decode('utf-8-sig')
    if not text.strip():raise ValueError('Pusty CSV.')
    delim=';' if ';' in text.splitlines()[0] else ','
    header,*body=csv.reader(io.StringIO(text),delimiter=delim,strict=True)
    if len(header)!=2 or not all(k.strip() for k in header):raise ValueError('Wymagane dwie kolumny.')
    rows=[]
    for row in body:
        if not row:continue
        if len(row)!=2 or not re.fullmatch(r'[0-9]{1,8}([.,][0-9]{1,2})?',row[1].strip()):
            raise ValueError('Nieprawidłowa kwota.')
        amount,_,gr=row[1].strip().replace(',','.').partition('.')
        rows.append([row[0].strip(),100*int(amount)+int(gr.ljust(2,'0'))])
    return validate(rows)

def store(file,data):
    name=file.with_name('.'+secrets.token_hex(8))
    try:
        with name.open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
        os.replace(name,file)
    finally:name.unlink(missing_ok=True)

class Usage:
    """Optional Linux desktop cgroup only. A 1 s sample is not an instantaneous peak."""
    def __init__(self,enabled):
        self.rows=[];self.stop=threading.Event()
        self.thread=threading.Thread(target=self.loop,daemon=True) if enabled else None
        if enabled:self.thread.start()
    def sample(self):
        try:
            path=Path('/sys/fs/cgroup')
            counts=dict(x.split() for x in (path/'cpu.stat').read_text().splitlines())
            self.rows.append([round(time.monotonic(),4),int(counts['usage_usec']),int((path/'memory.current').read_text())])
        except (OSError,ValueError,KeyError):pass
    def loop(self):
        self.sample()
        while not self.stop.wait(1):self.sample()
    def finish(self):
        if not self.thread:return None
        self.stop.set();self.thread.join()
        self.sample()
        if len(self.rows)<2:return None
        a,b=self.rows[0],self.rows[-1]
        return dict(samples=len(self.rows),MiB_max=round(max(x[2] for x in self.rows)/2**20,2),
             MiB_mean=round(sum(x[2] for x in self.rows)/len(self.rows)/2**20,2),
             cpu_one_core_pct=round((b[1]-a[1])/max(.001,b[0]-a[0])/10000,2),scope='desktop container only, sampled every second')

OFFICE = frozenset(('WRITER ODT','WRITER PDF','CALC ODS'))
COMMANDS = OFFICE | {'TOTAL SHOW','REPORT PACK','AUDIT OCR'}

def route(dsl):
    """Compile only supported products. Commands are never passed to a shell."""
    if (type(dsl) is not list or not 1<=len(dsl)<=4 or
            any(type(x) is not str or x not in COMMANDS for x in dsl)
            or len(set(dsl))!=len(dsl)):
        raise ValueError('Nieprawidłowy zestaw poleceń.')
    office=bool(OFFICE.intersection(dsl))
    audit='AUDIT OCR' in dsl
    if 'REPORT PACK' in dsl or (office and audit):return 'report'
    if office:return 'documents'
    return 'audit' if audit else 'total'

def routed_job(request_id):
    if type(request_id) is not str or not re.fullmatch('[a-f0-9]{32}',request_id):
        raise ValueError('Nieprawidłowy identyfikator.')
    return 'pagevm-router-'+request_id

def rows_digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def acquire(folder):
    """Keep the same process-level lock from HTTP acceptance through publication."""
    import fcntl
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if folder.is_symlink():raise ValueError('Nieprawidłowy katalog wyników.')
    stream=os.fdopen(os.open(folder/'.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'w')
    try:
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        stream.close()
        raise
    return stream

def valid_outputs(info, out, *, archive=False):
    """Check all result files, adapter evidence and, on read, the distributed copy."""
    def check(ok):
        if not ok:raise ValueError('Niepełny lub niespójny wynik.')
    check(info['schema']==SCHEMA and info['status']=='ok' and info['stage']=='done')
    check(info['job']==out.name==routed_job(info['requestId']) and not out.is_symlink())
    check(info['source']=='kiosk' and info['workflow']==route(info['dsl']))
    task=plan(info['workflow'])
    check(info['finished']==task['steps'] and set(info['steps'])==set(task['steps']))
    check(set(info['files'])==set(task['files']))
    check(type(info['count']) is int and 1<=info['count']<=2000)
    check(re.fullmatch('[0-9a-f]{64}',info['rowsSHA256']))
    check(type(info['amountCents']) is int and 0<=info['amountCents']<20000000000000)
    for name in task['steps']:
        r=info['steps'][name]['result']
        if name=='tts':
            check(r['sha256']==info['files']['result.wav']['sha256'] and r['frames']>0)
            continue
        check(r['ok'] is True and r['amountCents']==info['amountCents'] and r['rows']==info['count'])
        if name=='pty':check(r['tty'] is True and r['total']==info['amountCents'])
        if name=='web':
            check(r['ocrCents']==info['amountCents'] and r['imageSHA256']==info['files']['total.png']['sha256'])
            check(r['pageErrors']==0 and r['blockedRequests']==0 and r['chartBars']==min(5,info['count']))
        if name=='uno':check(all(r[k] is True for k in ('calcReadBack','writerReadBack','pdfHeader')))
    for name,meta in info['files'].items():
        p=out/name
        check(p.is_file() and not p.is_symlink() and 0<p.stat().st_size==meta['bytes'])
        check(hashlib.sha256(p.read_bytes()).hexdigest()==meta['sha256'])
    if archive:
        target=Path.home()/'Downloads'/(out.name+'.zip')
        check(target.is_file() and not target.is_symlink())
        with zipfile.ZipFile(target) as z:
            check(sorted(z.namelist())==sorted(task['files']+['result.json']))
            check(z.getinfo('result.json').file_size<=100000 and json.loads(z.read('result.json'))==info)
            for name,meta in info['files'].items():
                check(z.getinfo(name).file_size==meta['bytes'] and hashlib.sha256(z.read(name)).hexdigest()==meta['sha256'])
    return True


def execute(rows, *, voice_file=None, desktop=False, base=None, workflow='report',source='data',
            dsl=None,request_id=None,_lease=None):
    task=plan(workflow,bool(voice_file))
    if desktop and os.environ.get('PAGEVM_AUTO')!='1':raise RuntimeError('Uruchom pulpit z --auto.')
    rows=validate(rows)
    expected=sum(n for _,n in rows)
    folder=AREA if desktop else Path(base or 'out/tasks')
    if dsl is not None or request_id is not None:
        if not desktop or source!='kiosk' or voice_file or route(dsl)!=workflow:
            raise ValueError('Nieprawidłowy plan wykonawcy.')
        job=routed_job(request_id)
    else:
        job='pagevm-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(4)
    try:lease=_lease if _lease is not None else acquire(folder)
    except BlockingIOError:raise RuntimeError('Inne zadanie jest aktywne.') from None
    with lease:
        folder=folder.resolve()
        out=folder/job
        if dsl is None or _lease is None:out.mkdir(mode=0o700)
        elif out.is_symlink() or not out.is_dir():raise ValueError('Nieprawidłowa rezerwacja.')
        start=time.perf_counter()
        sampler=Usage(desktop)
        manifest={'schema':SCHEMA,'job':job,'status':'running','stage':'input','count':len(rows),
         'amountCents':expected,'finished':[],'steps':{},'files':{},'engine':'local','currency':'PLN','workflow':workflow,'source':source}
        if dsl is not None:
            manifest.update(requestId=request_id,dsl=dsl,rowsSHA256=rows_digest(rows))
        def update():
            manifest['ms']=round((time.perf_counter()-start)*1000,2)
            store(out/'result.json',manifest)
            store(folder/'latest.json',manifest)
        def step(name,action):
            manifest['stage']=name;update()
            since=time.perf_counter()
            result=action()
            if result.get('ok',True) is not True:raise RuntimeError('Brak potwierdzenia.')
            if name in ('pty','web','uno') and result.get('amountCents')!=expected:raise ValueError('Rozbieżność kwot.')
            if name=='web' and result.get('ocrCents')!=expected:raise ValueError('OCR nie potwierdził wyniku.')
            if name=='uno' and not all(result.get(k) for k in ('calcReadBack','writerReadBack','pdfHeader')):raise ValueError('Błąd odczytu dokumentu.')
            manifest['steps'][name]={'ms':round((time.perf_counter()-since)*1000,2),'result':result}
            manifest['finished'].append(name)
            update()
        def listen():
            try:
                value=voice.recognize(voice_file)
            finally:
                # Single command per task. Release the acoustic model before opening another GUI.
                voice._load_model.cache_clear()
            if value!='uruchom raport':raise ValueError('Brak komendy uruchomienia raportu.')
            return {'command':value,'engine':'Vosk','demo':voice_file==SAMPLE}
        try:
            if voice_file:step('voice',listen)
            step('pty',lambda:tui.check(out,rows,expected))
            if 'web' in task['steps']:step('web',lambda:web_ocr.visit(out,rows,expected))
            if 'uno' in task['steps']:step('uno',lambda:office_uno.produce(out,rows,expected))
            step('tts',lambda:voice.speak(out,expected))
            manifest['stage']='verify'
            for f in task['files']:
                path=out/f
                if not path.is_file() or path.is_symlink() or not path.stat().st_size:raise ValueError('Brak artefaktu.')
                manifest['files'][f]={'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
            manifest['usage']=sampler.finish()
            manifest.update(stage='done',status='ok')
            manifest['ms']=round((time.perf_counter()-start)*1000,2)
            if dsl is not None:
                valid_outputs(manifest,out)
                manifest['verified']=True
            if not desktop:store(out/'result.json',manifest)
            if desktop:
                downloads=Path.home()/'Downloads'
                if not downloads.is_dir() or downloads.is_symlink():raise ValueError('Brak Downloads.')
                target=downloads/(job+'.zip')
                with tempfile.NamedTemporaryFile(dir=downloads,prefix='.') as tmp:
                    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED) as z:
                        for f in task['files']:z.write(out/f,f)
                        z.writestr('result.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
                    tmp.flush()
                    os.link(tmp.name,target)
                store(out/'result.json',manifest)
            store(folder/'latest.json',manifest)
        except Exception as exc:
            if dsl is not None:manifest['verified']=False
            manifest.update(status='failed',error=type(exc).__name__,usage=sampler.finish())
            update()
            raise
        return manifest

def main(args=None):
    p=argparse.ArgumentParser(description='Wykonaj zatwierdzony raport z arkusza na lokalnym sprzęcie.')
    p.add_argument('--csv',type=Path,default=SHEET)
    p.add_argument('--out',type=Path)
    p.add_argument('--desktop',action='store_true',help=argparse.SUPPRESS)
    p.add_argument('--workflow',choices=tuple(WORKFLOWS),default='report')
    p.add_argument('--plan',action='store_true',help='Pokaż plan bez uruchamiania.')
    p.add_argument('--stream-zip',action='store_true',help=argparse.SUPPRESS)
    group=p.add_mutually_exclusive_group()
    group.add_argument('--voice-demo',action='store_true',help='Wymagaj rozpoznania dołączonej próbki WAV przez Vosk.')
    group.add_argument('--voice',type=Path,help='Wymagaj nagrania z komendą „uruchom raport”.')
    a=p.parse_args(args)
    if a.desktop and a.out:p.error('Pulpit używa własnego katalogu.')
    os.umask(0o077)
    try:
        import portable
        if a.plan:
            print(json.dumps(plan(a.workflow,bool(a.voice_demo or a.voice)),indent=2));return 0
        if a.stream_zip and (not a.desktop or sys.stdout.isatty()):p.error('Wymagany strumień do pliku.')
        rows=parse_csv(sys.stdin.buffer.read(600001) if str(a.csv)=='-' else portable._read(a.csv,600000))
        result=execute(rows,voice_file=SAMPLE if a.voice_demo else a.voice,desktop=a.desktop,base=a.out,workflow=a.workflow,source='sample' if a.csv==SHEET else 'csv')
        if a.stream_zip:
            import shutil
            with (Path.home()/'Downloads'/(result['job']+'.zip')).open('rb') as file:
                shutil.copyfileobj(file,sys.stdout.buffer)
            return 0
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except Exception as exc:
        summary=str(exc).splitlines()
        print('PageVM •',type(exc).__name__,(summary[0] if summary else '')[:180],file=sys.stderr)
        return 1
if __name__=='__main__':raise SystemExit(main())

