"""Read the last PageVM kiosk results in a running --auto desktop. No GUI control."""
import json,sys,zipfile,io,wave,re
from pathlib import Path
sys.path.insert(0,'/app/light')
from runner import executor

def inspect(out):
    def require(condition):
        if not condition:raise ValueError('Niespójny wynik '+out.name)
    info=json.loads((out/'result.json').read_text())
    require(info['verified'] and executor.valid_outputs(info,out,archive=True))
    with zipfile.ZipFile(Path.home()/'Downloads'/(out.name+'.zip')) as z:
        require(z.testzip() is None)
        with wave.open(io.BytesIO(z.read('result.wav'))) as wav:
            require(wav.getnframes()==info['steps']['tts']['result']['frames'])
        if 'uno' in info['steps']:
            for name in ['ledger.ods','report.odt']:
                with zipfile.ZipFile(io.BytesIO(z.read(name))) as doc:
                    require(doc.testzip() is None and b'Razem' in doc.read('content.xml'))
            require(z.read('report.pdf').startswith(b'%PDF-'))
        if 'web' in info['steps']:
            require(z.read('total.png').startswith(bytes.fromhex('89504e470d0a1a0a')))
    return {k:info.get(k) for k in ['dsl','workflow','count','amountCents','ms','usage','verified']}

def main():
    limit=int(sys.argv[1]) if len(sys.argv)>1 else 1
    if not 1<=limit<=100:raise ValueError('Wybierz od 1 do 100 zadań.')
    runs=sorted([p for p in executor.AREA.glob('pagevm-router-*') if re.fullmatch('pagevm-router-[a-f0-9]{32}',p.name)
                 and p.is_dir() and not p.is_symlink() and (p/'result.json').is_file() and (Path.home()/'Downloads'/(p.name+'.zip')).is_file()],
                key=lambda p:(p/'result.json').stat().st_mtime_ns,reverse=True)
    if len(runs)<limit:raise SystemExit('Za mało zadań w bieżącym woluminie.')
    print(json.dumps(dict(ok=True,samples=[inspect(p) for p in runs[:limit]])))
if __name__=='__main__':main()
