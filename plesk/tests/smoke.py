"""Loopback HTTP test of the public tree. Only test on your own local server."""
import argparse
import hashlib
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit
import json

DOCROOT = Path(__file__).resolve().parents[1]/'httpdocs'
MIMES = {
    'wav':'audio/wav','html':'text/html','css':'text/css','js':'application/javascript','mjs':'application/javascript',
    'svg':'image/svg+xml','txt':'text/plain','webmanifest':'application/manifest+json',
    'wasm':'application/wasm','onnx':'application/octet-stream','json':'application/json',
}
HEADERS = {
    'cross-origin-opener-policy':'same-origin',
    'cross-origin-embedder-policy':'require-corp',
    'cross-origin-resource-policy':'same-origin',
    'x-content-type-options':'nosniff',
    'x-frame-options':'DENY',
    'referrer-policy':'no-referrer',
    'cache-control':'no-cache'
}

def run(port):
    count=0
    def request(method, url):
        nonlocal count
        http=HTTPConnection('127.0.0.1',port,timeout=20)
        try:
            http.request(method,url)
            r=http.getresponse()
            count+=1
            return r.status,dict((k.lower(),v) for k,v in r.getheaders()),r.read()
        finally:
            http.close()
    for path in ('/', '/index.php?redirect=https://invalid.example/', '/local'):
        code,headers,_=request('GET',path)
        assert code in (301,302,307,308), (path,code)
        target=urlsplit(headers['location'])
        assert target.hostname in (None,'127.0.0.1') and target.path=='/local/' and not target.query,target
    site=DOCROOT/'local'
    for f in sorted(site.iterdir()):
        if not f.is_file():continue
        rel='/local/'+f.name
        code,headers,b=request('GET',rel)
        assert code==200 and hashlib.sha256(b).digest()==hashlib.sha256(f.read_bytes()).digest(), (f.name,code)
        assert headers['content-type'].split(';')[0]==MIMES[f.suffix[1:]], (f.name,headers)
        for k,v in HEADERS.items():assert headers.get(k)==v,(f.name,k,headers.get(k))
        if f.suffix=='.wasm':assert b[:4]==b'\0asm', f.name
    for filename,mime in {'vosk.js':'application/javascript','pl-0.22.tar.gz':'application/gzip'}.items():
        rel='/local/vendor/'+filename
        code,headers,b=request('GET',rel)
        assert code==200 and headers.get('content-type','').split(';')[0]==mime,(rel,code,headers)
        for k,v in HEADERS.items():assert headers.get(k)==v,(rel,k,headers.get(k))
        f=site/'vendor'/filename
        assert len(b)==f.stat().st_size and not headers.get('content-encoding'),(rel,len(b),headers)
        digest=hashlib.sha256()
        with f.open('rb') as src:
            for chunk in iter(lambda:src.read(524288),b''):digest.update(chunk)
        assert hashlib.sha256(b).digest()==digest.digest(),rel
        del b
    if (site/'vendor'/'ready.json').is_file():
        marker=json.loads(request('GET','/local/vendor/ready.json')[2])
        entries=json.loads((site/'assets.json').read_bytes())
        assert marker['sha256']==entries[0]['sha256']
        for item in entries:
            code,headers,body=request('HEAD','/local/vendor/'+item['name'])
            assert code==200 and int(headers['content-length'])==item['bytes'] and not body
            assert headers['cross-origin-embedder-policy']=='require-corp'
            assert headers['content-type'].split(';')[0] in ('application/javascript', 'application/json', 'application/octet-stream','application/wasm')
    code,h,b=request('GET','/local/?prepare=1')
    assert code==200 and b==(site/'index.html').read_bytes() and h['cross-origin-embedder-policy']=='require-corp'
    code,h,b=request('HEAD','/local/sw.js')
    assert code==200 and not b and h['cache-control']=='no-cache'
    for path in ('/local/README.md','/local/private.php','/local/vendor/','/local/missing.js',
                 '/bin/verify.php','/SHA256SUMS','/.htaccess','/local/vendor/other.tar.gz',
                 '/local/other.tar.gz','/local/demo.php.wav','/local/vendor/other.js'):
        code,_,_=request('GET',path)
        assert code in (403,404), (path,code)
    for path in ('/local/','/local/sw.js','/local/vendor/vosk.js','/local/demo-office.wav'):
        code,_,_=request('POST',path)
        assert code in (403,405), (path,code)
    return dict(ok=True,http_checks=count,public_files=sum(1 for f in site.iterdir() if f.is_file()))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8080)
    print(json.dumps(run(parser.parse_args().port)))
