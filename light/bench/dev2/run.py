"""Independent runner benchmark. Requires the host dependencies listed in ../../runner/README.md."""
from pathlib import Path
import tempfile, sys, json, statistics, subprocess, hashlib, platform, time, zipfile, wave
import xml.etree.ElementTree as ET
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
def validate(dest, rec, total, workflow):
    assert rec['amountCents']==total and rec['workflow']==workflow and rec['status']=='ok'
    files={'terminal.txt','result.wav'}
    if workflow!='documents':files.add('total.png')
    if workflow!='audit':files.update(['ledger.ods','report.odt','report.pdf'])
    assert files==set(rec['files'])
    home=dest/rec['job']
    for key in files:
        assert rec['files'][key]['sha256']==hashlib.sha256((home/key).read_bytes()).hexdigest()
    with wave.open(str(home/'result.wav')) as w:
        assert w.getnchannels()==1 and w.getnframes()>0 and w.getsampwidth()==2
    if workflow!='documents':
        assert rec['steps']['web']['result']['ocrCents']==total
    if workflow!='audit':
        expected=f'{total//100},{total%100:02d}'
        pdf=subprocess.check_output(['pdftotext',str(home/'report.pdf'),'-'],text=True,timeout=25)
        assert expected in pdf
        with zipfile.ZipFile(home/'report.odt') as doc:
            assert expected in ''.join(ET.fromstring(doc.read('content.xml')).itertext())
        with zipfile.ZipFile(home/'ledger.ods') as sheet:assert 'SUM(' in sheet.read('content.xml').decode()
    return sorted(files)

def main():
    variants=[('report',45000,'Obudowa;160,20\nSterownik;230,40\nZasilanie;59,40'),
              ('report',48333,'Wydruk;300\nMateriał;179,41\nZłącza;3,92'),
              ('report',256303,'Transport;1592,60\nInstalacja;970,43'),
              ('audit',14105,'Napęd;0\nWkład;0,01\nCzęść;141,04'),
              ('documents',9032,'Śruby;9,99\nStal;80,33')]
    result=dict(os=platform.system()+' '+platform.machine(),python=platform.python_version(),
        method='Each sample runs in a new host process with a clean output folder. Report uses bundled voice WAV. CLI time includes Python startup and task, excludes independent output verification. No warm-up removed. No Docker.',samples=[])
    for workflow,total,body in variants:
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            src=folder/'input.csv'
            src.write_text('Element;Kwota\n'+body,encoding='utf-8')
            argv=[sys.executable,'-B',str(ROOT/'pagevm'),'task','--csv',str(src),'--out',str(folder),'--workflow',workflow]
            if workflow=='report':argv+=['--voice-demo']
            start=time.perf_counter()
            r=subprocess.run(argv,cwd=ROOT,timeout=240,check=True,stdout=subprocess.PIPE)
            wall=round(1000*(time.perf_counter()-start),1)
            rec=json.loads(r.stdout)
            proof=validate(folder,rec,total,workflow)
            sample=dict(workflow=workflow,amountCents=total,cli_ms=wall,task_ms=rec['ms'],
              phases_ms={k:v['ms'] for k,v in rec['steps'].items()},checked=proof,
              ocr_ms=rec['steps'].get('web',{}).get('result',{}).get('ocr_ms'),
              uno=rec['steps'].get('uno',{}).get('result',{}).get('transport'))
            print(workflow,total,wall,flush=True)
            result['samples'].append(sample)
    s=result['samples'][:3]
    result.update(report_median_ms=statistics.median(v['cli_ms'] for v in s),
        report_phase_medians_ms={k:statistics.median(v['phases_ms'][k] for v in s) for k in s[0]['phases_ms']},
        ok=True)
    (OUT/'host.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(result['report_median_ms'])
if __name__=='__main__':main()
