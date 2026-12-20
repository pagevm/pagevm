"""Verify the bundled automation evidence and produce a small JSON report. Stdlib only."""
import json,sys
from pathlib import Path
here=Path(__file__).resolve().parent
def read(name):return json.loads((here/(name+'.json')).read_text(encoding='utf-8'))
def need(match,label):
    if not match:raise ValueError('Niespójność danych: '+label)
def summary():
    local=read('local-voice')
    host=read('desktop-voice')
    policy=read('policy')
    need(local['ok'] and local['offline'] and local['via_service_worker'] and local['php_stopped'] and not local['external'],'offline')
    for key in ('manual_after_revoke','manual_after_reload','unsaved_draft_preserved','journal_checked'):
        need(local[key],key)
    need(policy['starts']==len(policy['ok'])==3 and len(policy['deny'])==19,'policy')
    tasks=[]
    def add(where,name,source,dsl,total,speech,plan,execution):
        tasks.append(dict(platform=where,test=name,source=source,dsl=dsl,
            total_ms=total,speech_ms=speech,plan_ms=plan,execution_ms=execution))
    for sample in local['samples']:
        p=sample['proof']
        auto=p['autonomy']
        need(p['verified'] and p['engine']=='local' and 'grantId' not in auto,'local')
        add('Local',sample['test'],auto['source'],p['dsl'],sample['ui_ms'],(auto.get('speech') or {}).get('ms'),p['planningMs'],p['executeAndVerifyMs'])
    for sample in host['samples']:
        need(sample['verified'],'host')
        add('Host',sample['workflow'],sample['source'],sample['dsl'],sample['ui_ms'],(sample.get('speech') or {}).get('ms'),sample['plan_ms'],sample['execution_ms'])
    rec=read('compose-recheck')
    log=read('novnc-session')
    need(rec['ok'] and 'grantId' not in json.dumps(log),'recheck')
    jobs={r['requestId']:r for r in log if r['event']=='Zweryfikowano' and r['source']=='voice'}
    need(len(jobs)==len(rec['samples'])==2,'novnc jobs')
    for name in ['office','audit']:
        result=read('docker-'+name)
        uid=result['requestId'];evt=jobs[uid]
        evidence=next(s for s in rec['samples'] if s['requestId']==uid)
        need(result['status']=='ok' and result['verified'] and result['amountCents']==evt['amountCents']==evidence['amountCents']==140000 and result['rowsSHA256']==evt['rowsSHA256'],'guest totals')
        need(result['dsl']==evidence['dsl'] and evt['detail']==' → '.join(result['dsl']),'guest dsl')
        add('noVNC QEMU',name,'voice',result['dsl'],evt['totalMs'],evt['speechMs'],evt['planMs'],result['ms'])
    return dict(tasks=tasks,verified=len(tasks),refusals=dict(local=len(local['refusals']),host=len(host['refusals']),policy=len(policy['deny'])))
if __name__=='__main__':print(json.dumps(summary(),ensure_ascii=False,indent=2))
