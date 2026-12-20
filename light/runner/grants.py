"""One volatile automation grant per kiosk. The caller serializes access with gate."""
import re
import secrets
import threading
import time
from dataclasses import dataclass, field

from runner import executor

gate=threading.Lock()
LIMITS={'maxRows':(1,500),'maxCents':(0,4999999999500),'maxRuns':(1,50),'ttlSec':(1,3600)}
EFFECTS={'total':frozenset({'TOTAL SHOW'}),
         'documents':executor.OFFICE | {'TOTAL SHOW'},
         'audit':frozenset({'TOTAL SHOW','AUDIT OCR'}),
         'report':executor.COMMANDS}


class Denied(Exception):
    pass


@dataclass
class Grant:
    token: str = field(repr=False)
    expires_at: int
    deadline: float
    ops: frozenset
    max_rows: int
    max_cents: int
    remaining: int
    voice: bool
    spoken: tuple = ()


def identifier(token):
    if type(token) is not str or not re.fullmatch('[a-f0-9]{64}',token):
        raise Denied()
    return token


def issue(server,body):
    if set(body)!=set(LIMITS)|{'ops','voice'} or type(body['voice']) is not bool:
        raise ValueError()
    for key,(lo,hi) in LIMITS.items():
        if type(body[key]) is not int or not lo<=body[key]<=hi:
            raise ValueError()
    ops=body['ops']
    if (type(ops) is not list or not 1<=len(ops)<=len(executor.COMMANDS) or
        any(type(s) is not str or s not in executor.COMMANDS for s in ops) or
        len(set(ops))!=len(ops)):
        raise ValueError()
    grant=Grant(secrets.token_hex(32),int(time.time()*1000)+body['ttlSec']*1000,
                time.monotonic()+body['ttlSec'],frozenset(ops),body['maxRows'],
                body['maxCents'],body['maxRuns'],body['voice'])
    server._pagevm_grant=grant
    return dict(grantId=grant.token,expiresAt=grant.expires_at,remaining=grant.remaining)


def revoke(server,body):
    if set(body)!={'grantId'}:raise ValueError()
    token=identifier(body['grantId'])
    grant=getattr(server,'_pagevm_grant',None)
    if grant is None or not secrets.compare_digest(grant.token,token):
        raise Denied()
    server._pagevm_grant=None
    return dict(revoked=True,remaining=0)


def current(server):
    grant=getattr(server,'_pagevm_grant',None)
    if grant and (time.monotonic()>=grant.deadline or time.time()*1000>=grant.expires_at):
        server._pagevm_grant=grant=None
    return grant


def require(server,token,source):
    grant=current(server)
    if (grant is None or not secrets.compare_digest(grant.token,identifier(token)) or
        grant.remaining<=0 or (source=='voice' and not grant.voice)):
        raise Denied()
    return grant


def authorize(server,auto,dsl,rows,workflow):
    if auto is None:
        if current(server) is not None:raise Denied()
        return None
    token,source=auto
    grant=require(server,token,source)
    if (len(rows)>grant.max_rows or sum(v for _,v in rows)>grant.max_cents or
        not set(dsl)<=grant.ops or not EFFECTS[workflow]<=grant.ops):
        raise Denied()
    if source=='voice' and tuple(dsl)!=grant.spoken:
        raise Denied()
    return grant
