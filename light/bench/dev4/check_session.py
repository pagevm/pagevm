"""Run in the --auto desktop after exporting a voice test session in the kiosk."""
from pathlib import Path
import sys,json,re,zipfile,io,wave
sys.path.insert(0,'/app/light')
from runner import executor

def require(test,why):
    if not test: raise ValueError(why)

def inspect(row):
    rid=row['requestId']
    require(re.fullmatch(r'[0-9a-f]{32}',rid),'Identyfikator')
    folder=executor.AREA/executor.routed_job(rid)
    info=json.loads((folder/'result.json').read_text())
    require(info['verified'] and executor.valid_outputs(info,folder,archive=True),'Wyniki wykonawcy')
    for key in ['amountCents','rowsSHA256','requestId']:
        require(info[key]==row[key],key)
    require(row['detail']==' → '.join(info['dsl']),'DSL')
    require(0<row['speechMs']<=row['totalMs'] and 0<=row['planMs']<=row['totalMs'],'Zegary')
    with zipfile.ZipFile(Path.home()/'Downloads'/(folder.name+'.zip')) as z:
        require(z.testzip() is None,'ZIP')
        with wave.open(io.BytesIO(z.read('result.wav'))) as wav:
            require(wav.getnframes()==info['steps']['tts']['result']['frames'],'WAV')
        if 'uno' in info['steps']:
            for name in ['ledger.ods','report.odt']:
                with zipfile.ZipFile(io.BytesIO(z.read(name))) as doc:
                    require(doc.testzip() is None and b'Razem' in doc.read('content.xml'),name)
            require(z.read('report.pdf').startswith(b'%PDF-'),'PDF')
        if 'web' in info['steps']:
            require(z.read('total.png').startswith(bytes.fromhex('89504e470d0a1a0a')),'PNG')
        names=z.namelist()
    return dict(requestId=rid,files=names,ms=info['ms'],usage=info.get('usage'),dsl=info['dsl'],
                amountCents=info['amountCents'],verified=True)

def main():
    name=sys.argv[1] if len(sys.argv)>1 else 'PageVM-sesja.json'
    require(re.fullmatch(r'PageVM-sesja( \(\d+\))?\.json',name),'Wybierz zapis sesji')
    journal=json.loads((Path.home()/'Downloads'/name).read_text())
    selected=[r for r in journal if r['event']=='Zweryfikowano' and r['source']=='voice']
    require(len({r['requestId'] for r in selected})==len(selected),'Powtórne użycie ID')
    require({'CALC ODS → WRITER PDF','TOTAL SHOW → AUDIT OCR'}<={r['detail'] for r in selected},'Brakuje złożonych zadań')
    print(json.dumps(dict(ok=True,samples=[inspect(r) for r in selected])))

if __name__=='__main__':main()
