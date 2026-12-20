"""Inspect Chromium isolation without logging URLs, cookies, or command lines."""
import json
from pathlib import Path
import sys
import time

BAD = {'--no-sandbox','--disable-namespace-sandbox','--disable-seccomp-filter-sandbox',
       '--disable-gpu-sandbox','--single-process'}
HOMES = {'chromium':'kiosk', 'inner':'browser'}


def report(proc=Path('/proc')):
    groups = {}
    def command(p):
        # Chromium may rewrite argv as a single process title after fork.
        data=(p/'cmdline').read_bytes().decode(errors='replace').strip('\0')
        return data.split('\0') if '\0' in data else data.split()
    def profile_of(p, args):
        # A renderer can omit --user-data-dir. Follow the Chromium zygote
        # parent chain rather than guessing which instance owns the process.
        for _ in range(10):
            profile = next((Path(arg.split('=',1)[1]).name for arg in args if arg.startswith('--user-data-dir=')), '')
            if profile in HOMES:
                return profile
            parent=next((x for x in (p/'status').read_text().splitlines() if x.startswith('PPid:')),None)
            if not parent:
                return ''
            p=proc/str(int(parent.split()[1]))
            if (p/'comm').read_text().strip()!='chromium':
                return ''
            args=command(p)
        return ''
    for p in proc.glob('[0-9]*'):
        try:
            if (p/'comm').read_text().strip() != 'chromium':
                continue
            args = command(p)
            kind = next((arg[7:] for arg in args if arg.startswith('--type=')), 'browser')
            if kind not in ('renderer','browser'):
                continue
            if kind=='browser' and not any(a.startswith('--user-data-dir=') for a in args):
                continue
            profile = profile_of(p,args)
            if profile not in HOMES:
                continue
            st = dict(line.split(':',1) for line in (p/'status').read_text().splitlines() if ':' in line)
            detail = dict(uid=int(st['Uid'].split()[1]), pid_depth=len(st['NSpid'].split()),
                          filters=int(st.get('Seccomp_filters','0')), mode=int(st['Seccomp']),
                          no_new_privs=int(st['NoNewPrivs']), no_capabilities=int(st['CapEff'],16)==0,
                          flags_ok=not any(a.split('=')[0] in BAD for a in args))
        except (OSError,ValueError,KeyError,IndexError):
            continue
        entry = groups.setdefault(HOMES[profile],{'browser':[],'renderer':[]})
        entry[kind].append(detail)
    for entry in groups.values():
        roots = entry['browser']
        children = entry['renderer']
        entry['ok'] = (len(roots)==1 and bool(children)
          and all(v['uid']!=0 and v['mode']==2 and v['no_new_privs']==1 and v['flags_ok']
                  and v['no_capabilities'] for v in roots+children)
          and all(v['filters']>roots[0]['filters']>=1 and v['pid_depth']>roots[0]['pid_depth'] for v in children))
    return {'ok':'kiosk' in groups and all(g['ok'] for g in groups.values()),'profiles':groups}


if __name__=='__main__':
    both = '--both' in sys.argv
    for _ in range(10):
        result=report()
        if result['ok'] and (not both or 'browser' in result['profiles']):
            break
        time.sleep(1)
    else:
        result['ok']=False
    print(json.dumps(result,sort_keys=True))
    sys.exit(0 if result['ok'] else 1)
