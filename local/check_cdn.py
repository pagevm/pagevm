#!/usr/bin/env python3
"""Public CDN probe, no browser or binary cache. Requires curl with Brotli."""
import json, hashlib, subprocess, time
from pathlib import Path
from urllib.parse import urlsplit

def probe(entry):
    url=entry['url']
    if urlsplit(url).netloc not in ('cdn.jsdelivr.net','cdn.zetaoffice.net'):raise ValueError('host')
    start=time.monotonic()
    sha=hashlib.sha256();received=0
    with subprocess.Popen(['curl','-q','--proto','=https','--compressed','--silent','--max-time','90',
                           '--write-out','%{stderr}%{size_download} %{response_code}',url],
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL) as req:
        while chunk:=req.stdout.read(128*1024):
            received+=len(chunk)
            if received>entry['bytes']:
                req.kill();break
            sha.update(chunk)
        code=req.wait()
        info=req.stderr.read().decode().strip().split()
    if len(info)!=2:info=['0','000']
    return {'name':entry['name'],'status':int(info[1]),'bytes_downloaded':int(info[0]),
            'decoded_bytes':received,'seconds':round(time.monotonic()-start,3),'curl_exit':code,
            'ok':code==0 and info[1]=='200' and received==entry['bytes'] and sha.hexdigest()==entry['sha256']}

if __name__=='__main__':
    data=[probe(e) for e in json.loads(Path(__file__).with_name('assets.json').read_text(encoding='utf-8'))]
    result={'method':'curl HTTPS GET --compressed, decoded SHA-256 vs assets.json, no JavaScript execution',
            'requests':data,'downloaded_bytes':sum(r['bytes_downloaded'] for r in data),
            'ok':all(r['ok'] for r in data)}
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['ok'] else 1)
