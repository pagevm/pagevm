"""Check recorded evidence, print JSON summary. This does not start a new benchmark."""
from pathlib import Path
import hashlib,json,math,statistics
here=Path(__file__).resolve().parent
def read(name):return json.loads((here/(name+'.json')).read_text(encoding='utf-8'))
def need(test):
    if not test:raise ValueError('Niepełny lub niespójny zestaw wyników')
def main():
    result={}
    digest=hashlib.sha256((here.parents[2]/'local/route.onnx').read_bytes()).hexdigest()
    for name in ['router','router-new']:
        obj=read(name)
        samples=obj['samples']
        need(obj['offline'] and obj['sha256']==digest and len(obj['checks'])>=17 and all(obj['checks']))
        need(all(s['code']=='STOP' for s in samples if s['want']=='STOP'))
        need([[s['cmd'],s['want']] for s in samples]==read('blind' if name=='router' else 'newcases'))
        positives=sorted(s['ms'] for s in samples if s['want']!='STOP')
        result[name]=dict(correct=sum(s['code']==s['want'] for s in samples),count=len(samples),
            refused=sum(s['code']=='STOP' for s in samples),median_positive_ms=statistics.median(positives),
            p95_positive_ms=positives[math.ceil(.95*len(positives))-1])
    for name in ('offline','restart'):
        obj=read(name)
        need(obj['offline'] and obj['via_service_worker'] and obj['php_stopped'] and not obj['errors'] and not obj['external'])
        need(obj['unsaved_draft_preserved'] and obj['refusal'] and obj['ok'] and len(obj['samples'])==4)
        checks=[]
        for sample in obj['samples']:
            p=sample['proof']
            need(p['verified'] and p['modelSHA256']==digest and p['dsl']==[r['step'] for r in p['completed']])
            for item in p['completed']:
                need(item['verified'])
                if 'name' in item:need(item['independentCheck']=='content+sha256')
            checks.append([p['dsl'],p['amountCents'],p['planningMs'],p['executeAndVerifyMs'],sample['ui_ms']])
        result[name]=checks
    host=read('desktop-host')
    need(host['ok'] and {x['workflow'] for x in host['samples']}=={'audit','report','documents','total'})
    result['desktop_host_ms']={x['workflow']:x['ms'] for x in host['samples']}
    docker={}
    for path in sorted(here.glob('docker-*.json')):
        x=read(path.stem)
        need(x['status']=='ok' and x['verified'] and x['amountCents']==140000 and x['count']==5)
        need(x['steps']['pty']['result']['tty'] and x['steps']['tts']['result']['frames']>0)
        if 'uno' in x['steps']:need(all(x['steps']['uno']['result'][k] for k in ('calcReadBack','writerReadBack','pdfHeader')))
        if 'web' in x['steps']:need(x['steps']['web']['result']['ocrCents']==x['amountCents'])
        docker[x['workflow']]=[x['ms'],x['usage']['MiB_max'],x['usage']['cpu_one_core_pct']]
    need({'documents','total'}<=set(docker))
    result['compose_ms_peakMiB_cpuPercent']=docker
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
