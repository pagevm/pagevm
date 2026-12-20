"""Exercise an already running PageVM --auto desktop and verify every returned archive."""
import argparse, hashlib, io, json, statistics, subprocess, tempfile, time, wave, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parents[3]
BASE={'terminal.txt','result.wav'}
PLANS={'report':(45000,['voice','pty','web','uno','tts']),
       'documents':(9032,['pty','uno','tts']),
       'audit':(14105,['pty','web','tts'])}

def check(path,workflow):
    def require(condition,reason):
        if not condition:raise ValueError(reason)
    total,steps=PLANS[workflow]
    files=BASE|({'total.png'} if 'web' in steps else set())|({'ledger.ods','report.odt','report.pdf'} if 'uno' in steps else set())
    with zipfile.ZipFile(path) as z:
        require(len(z.infolist())==len(files)+1 and set(z.namelist())==files|{'result.json'},'Niekompletna lista plików.')
        require(sum(it.file_size for it in z.infolist())<16*1024**2,'Zbyt duża próbka.')
        require(z.testzip() is None,'Błąd CRC.')
        data=json.loads(z.read('result.json'))
        require(data['workflow']==workflow and data['schema']=='pagevm.task/1' and data['status']=='ok','Zły stan.')
        require(data['finished']==steps and data['amountCents']==total,'Niezgodny plan lub suma.')
        require(set(data['files'])==files,'Rozbieżność rejestru.')
        for name in files:
            b=z.read(name)
            require(data['files'][name]==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),'Błąd SHA-256.')
        with wave.open(io.BytesIO(z.read('result.wav'))) as wav:
            require(wav.getnframes()>0 and wav.getnchannels()==1,'Nieprawidłowy WAV.')
        amounts=f'{total//100},{total%100:02d}'
        require(amounts in z.read('terminal.txt').decode(),'Błąd PTY.')
        if 'voice' in steps:require(data['steps']['voice']['result']['command']=='uruchom raport','Błąd STT.')
        if 'web' in steps:
            require(data['steps']['web']['result']['ocrCents']==total,'Błąd OCR.')
            require(z.read('total.png').startswith(b'\x89PNG'),'Brak PNG.')
        if 'uno' in steps:
            with zipfile.ZipFile(io.BytesIO(z.read('ledger.ods'))) as ods:
                require(b'SUM(' in ods.read('content.xml'),'Brak formuły.')
            with zipfile.ZipFile(io.BytesIO(z.read('report.odt'))) as odt:
                require(amounts in ''.join(ET.fromstring(odt.read('content.xml')).itertext()),'Błąd Writer.')
            require(z.read('report.pdf').startswith(b'%PDF-'),'Błąd PDF.')
    return data

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeat',type=int,default=1,choices=range(1,11))
    args=parser.parse_args()
    out=ROOT/'out'
    out.mkdir(exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix='compose-test-',dir=out))
    report={'runs':[],'ok':False,'scope':'CLI in active Compose, including archive transfer. No build or desktop startup.'}
    target=folder/'benchmark.json'
    print(target,flush=True)
    for n in range(args.repeat):
        for workflow in PLANS:
            cmd=['sh','Tiger.sh','zadanie']
            if workflow!='report':
                src=folder/(workflow+'.csv')
                src.write_text('Nazwa;Kwota\n'+('A;9,99\nB;80,33\n' if workflow=='documents' else 'A;0\nB;0,01\nC;141,04\n'),encoding='utf-8')
                cmd.extend([str(src),workflow])
            before=set(out.glob('zadanie-*/raport.zip'))
            start=time.perf_counter()
            subprocess.run(cmd,check=True,cwd=ROOT)
            ms=round(1000*(time.perf_counter()-start),1)
            path,=set(out.glob('zadanie-*/raport.zip'))-before
            data=check(path,workflow)
            sample=dict(run=n+1,workflow=workflow,cli_ms=ms,task_ms=data['ms'],usage=data['usage'],
                        phases_ms={k:v['ms'] for k,v in data['steps'].items()},zip_bytes=path.stat().st_size)
            report['runs'].append(sample)
            target.write_text(json.dumps(report,indent=2)+'\n')
    report['median_ms']={w:statistics.median(s['cli_ms'] for s in report['runs'] if s['workflow']==w) for w in PLANS}
    report['ok']=True
    target.write_text(json.dumps(report,indent=2)+'\n')
    print(report['median_ms'])

if __name__=='__main__':main()
