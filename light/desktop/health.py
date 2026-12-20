"""Light check. No command line secrets, no CDP or direct Chromium hooks."""
import http.client
from pathlib import Path
import os,sys
try:
    ids=[int(p) for p in Path('/tmp/running').read_text().split()]
    if len(ids)!=3:sys.exit(1)
    for pid in ids:os.kill(pid,0)
    for port,path in ((6083,'/health'),(8079,'/health'),(8080,'/health')):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
        c.request('GET',path)
        r=c.getresponse()
        if r.status!=200 or not r.read():sys.exit(1)
        c.close()
except (OSError,ValueError,AssertionError,http.client.HTTPException):
    sys.exit(1)
