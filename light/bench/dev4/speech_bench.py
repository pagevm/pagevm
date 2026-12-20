"""Generate deterministic Polish samples; test STT only. No planner or executor."""
import argparse
import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import wave

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'light'))
from runner import speech

NAMES=['office','audit','mixed','total']
CALIBRATION=[('pl',150),('pl+f3',145),('pl',170),('pl+m3',155),('pl+f2',140)]
ADDITIONAL=[('pl+f4',155),('pl+m2',165),('pl+f3',125)]
COMMANDS={
    'office':'komputer zapisz arkusz i przygotuj dokument koniec',
    'audit':'komputer policz sumę i sprawdź ekran koniec',
    'mixed':'komputer przygotuj dokument i tabelę dla biura koniec',
    'total':'komputer policz sumę koniec',
    'deny':'komputer anuluj zadanie koniec',
}


def synth(dest,text,voice,speed):
    data=subprocess.check_output(['espeak-ng','-v',voice,'-s',str(speed),'--stdout',text],timeout=30)
    raw=subprocess.run(['ffmpeg','-loglevel','error','-i','pipe:0','-ar','16000','-ac','1','-f','s16le','pipe:1'],
                       input=data,capture_output=True,check=True,timeout=30).stdout
    with wave.open(str(dest),'wb') as wav:
        wav.setparams((1,2,16000,len(raw)//2,'NONE','not compressed'))
        wav.writeframes(raw)


def generate(folder,additional=False):
    variants=ADDITIONAL if additional else CALIBRATION
    for voice,speed in variants:
        cases={k:COMMANDS[k] for k in NAMES}
        cases['middle-no']=COMMANDS['office'].replace('komputer ','komputer nie ')
        cases['initial-no']='nie '+COMMANDS['office']
        if additional:
            cases.update({'missing-end':'komputer policz sumę',
                          'other':'komputer otwórz drzwi koniec',
                          'negated-total':'komputer nie policz sumy koniec',
                          'negated-second':'komputer zapisz arkusz i nie przygotuj dokument koniec',
                          'trailing-cancel':COMMANDS['office']+' anuluj'})
        if voice=='pl' and speed==150:cases['deny']=COMMANDS['deny']
        for k,text in cases.items():
            dest=folder/(k+'-'+voice+'-'+str(speed)+'.wav')
            synth(dest,text,voice,speed)
            raw=dest.read_bytes()
            sample=dict(id=dest.name,text=text,expected=text if k in NAMES else None,
                        duration_s=round((len(raw)-44)/32000,3),sha256=hashlib.sha256(raw).hexdigest())
            if voice=='pl' and speed==150 and k in COMMANDS:
                sample['matches_packaged_wav']=raw==(ROOT/'local'/('demo-'+k+'.wav')).read_bytes()
            yield sample


def native_recognize(item,path):
    start=time.monotonic()
    try:
        data=speech.recognize(path.read_bytes())
    except ValueError as exc:
        data={'error':str(exc)}
    return dict(data,ms=round(1000*(time.monotonic()-start),2))


def measure(corpus,recognize,folder):
    rows=[]
    for item in corpus:
        data=recognize(item,folder/item['id'])
        expected=item['expected']
        text=data.get('transcript')
        rows.append(dict(item,observed=text,ms=data['ms'],error=data.get('error'),correct=expected==text))
    allowed=[r for r in rows if r['expected'] is not None]
    rejected=[r for r in rows if r['expected'] is None]
    return dict(cases=len(rows),correct=sum(r['correct'] for r in rows),
                accepted_expected=sum(r['correct'] for r in allowed),positive_count=len(allowed),
                false_accepts=sum(not r['correct'] for r in rejected),negative_count=len(rejected),
                first_ms=rows[0]['ms'],median_after_first_ms=statistics.median(r['ms'] for r in rows[1:]),
                samples=rows)


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
    def end_headers(self):
        for k,v in [('Cross-Origin-Opener-Policy','same-origin'),('Cross-Origin-Embedder-Policy','require-corp'),
                    ('Cross-Origin-Resource-Policy','same-origin'),
                    ('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-eval';worker-src 'self' blob:")]:
            self.send_header(k,v)
        super().end_headers()


def browser(corpus,folder,vendor):
    from playwright.sync_api import sync_playwright
    (folder/'vendor').mkdir()
    for name in ('vosk.js','pl-0.22.tar.gz'):
        shutil.copyfile(vendor/name,folder/'vendor'/name)
    for name in ('speech.mjs','grammar.json'):
        shutil.copyfile(ROOT/'local'/name,folder/name)
    (folder/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>STT</title>')
    srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(folder)))
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=os.environ.get('PAGEVM_CHROMIUM'),chromium_sandbox=True)
            page=b.new_page()
            page.goto(f'http://127.0.0.1:{srv.server_port}/')
            def recognize(item,path):
                return page.evaluate("""async n=>{
                 const m=await import('./speech.mjs'), blob=await (await fetch(n)).blob();
                 const start=performance.now();
                 try {return await m.recognize(blob)}
                 catch(e){return {error:e.message,ms:Math.round((performance.now()-start)*100)/100}}
                }""",path.name)
            data=measure(corpus,recognize,folder)
            data['version']=b.version
            b.close()
            return data
    finally:
        srv.shutdown()
        srv.server_close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vendor',type=Path,default=ROOT/'plesk/httpdocs/local/vendor')
    parser.add_argument('--mode',choices=['both','native','browser'],default='both')
    parser.add_argument('--additional',action='store_true')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder=Path(work)
        corpus=list(generate(folder,args.additional))
        results=dict(scope='Synthetic Polish eSpeak NG + FFmpeg, loopback STT only, no execution.',
                     additional=args.additional,profiles=ADDITIONAL if args.additional else CALIBRATION,
                     synthetic=True,voice_runtime=subprocess.check_output(['espeak-ng','--version'],text=True).split('  Data')[0].strip(),
                     ffmpeg=subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0],
                     native_unload_per_call=os.environ.get('PAGEVM_AUTO')=='1')
        if args.mode!='browser':results['native']=measure(corpus,native_recognize,folder)
        if args.mode!='native':results['browser']=browser(corpus,folder,args.vendor)
        args.out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n')
        for k in ['native','browser']:
            if k in results:
                print(k,{name:v for name,v in results[k].items() if name!='samples'})
                for row in results[k]['samples']:
                    if not row['correct']:print(row['id'],row['observed'],row['error'])
        if any(results[k]['false_accepts'] for k in ['native','browser'] if k in results):
            raise SystemExit('Wykryto błędną akceptację. Sprawdź raport przed użyciem autonomii.')

if __name__=='__main__':main()
