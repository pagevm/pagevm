"""Private kiosk bridge. Validate the entire DSL and reserve the desktop before 202."""
import json, os, re, threading, zipfile, zlib
from runner import executor, grants

lock=threading.Lock()
fields=('status','stage','finished','amountCents','count','job','ms','error','source',
        'workflow','requestId','dsl','rowsSHA256','verified')

def snapshot(path):
    info=json.loads(path.read_text(encoding="utf-8"))
    if info.get('status')=='running':
        # A SIGKILL or a host reboot leaves a snapshot but releases the advisory lock.
        import fcntl
        with (executor.AREA/'.lock' if path.name=='result.json' else path.parent/'.lock').open('rb') as guard:
            try:fcntl.flock(guard,fcntl.LOCK_SH|fcntl.LOCK_NB)
            except BlockingIOError:return info
            info=json.loads(path.read_text(encoding="utf-8"))
            if info.get('status')=='running':
                info.update(status='failed',error='Interrupted')
    return info

def read_state(path,request_id=None):
    if not path.exists():return {'status':'idle','verified':False}
    info=snapshot(path)
    if not isinstance(info,dict):raise ValueError()
    approved=False
    if request_id is not None or 'requestId' in info:
        if request_id is not None and info.get('requestId')!=request_id:raise ValueError()
        if info.get('status')=='ok':
            try:
                out=executor.AREA/executor.routed_job(info['requestId'])
                approved=executor.valid_outputs(info,out,archive=True)
            except (TypeError,KeyError,OSError,ValueError,RuntimeError,zipfile.BadZipFile,zlib.error):
                info.update(status='failed',stage='verify',error='VerificationFailed')
    info['verified']=approved
    return {k:info.get(k) for k in fields}

def unique(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs):raise ValueError()
    return result


def decode(raw):
    body=json.loads(raw.decode('utf-8'),object_pairs_hook=unique)
    if type(body) is not dict:raise ValueError()
    return body


def parse_task(body):
    if type(body.get('voice')) is not bool:raise ValueError()
    dsl=None
    request_id=None
    auto=None
    workflow='report'
    routed={'rows','voice','dsl','requestId'}
    keys=set(body)
    if keys in (routed,routed|{'grantId','source'}):
        if body['voice']:raise ValueError()
        dsl=body['dsl']
        request_id=body['requestId']
        workflow=executor.route(dsl)
        executor.routed_job(request_id)
        if 'grantId' in body:
            if body['source'] not in ('voice','text'):raise ValueError()
            auto=(grants.identifier(body['grantId']),body['source'])
    elif keys!={'rows','voice'}:raise ValueError()
    return executor.validate(body['rows']),body['voice'],dsl,request_id,workflow,auto


def parse(raw):
    """Legacy helper used by contract tests."""
    return parse_task(decode(raw))[:5]


def listen(server,token,raw):
    if not lock.acquire(False):return 409,{}
    try:
        # Keep grant changes independent of slow recognition, recheck after STT.
        with grants.gate:
            grants.require(server,token,'voice').spoken=()
        try:
            from runner import speech
            result=speech.recognize(raw)
            dsl=speech.expected_dsl(result['transcript'])
        except ValueError:return 422,{}
        except Exception:return 503,{}
        with grants.gate:
            grants.require(server,token,'voice').spoken=tuple(dsl)
        return 200,result
    finally:
        lock.release()


def dispatch(h):
    if not getattr(h.server,'automation',False) or not h.allowed():return h.reply(403,{})
    if h.headers.get_all('X-PageVM-Task')!=[h.server.key]:return h.reply(403,{})
    path=executor.AREA/'latest.json'
    if h.command=='GET':
        match=re.fullmatch(r'/task/state(?:\?requestId=([0-9a-f]{32}))?',h.path)
        if not match:return h.reply(404,{})
        request_id=match[1]
        if request_id:path=executor.AREA/executor.routed_job(request_id)/'result.json'
        try:return h.reply(200,read_state(path,request_id))
        except (ValueError,TypeError,KeyError,OSError,RecursionError):return h.reply(503,{})
    if h.command!='POST' or h.path not in ('/task/start','/task/grant','/task/revoke','/task/listen'):
        return h.reply(404,{})
    audio=h.path=='/task/listen'
    if (h.headers.get_all('Origin')!=['http://127.0.0.1:'+str(h.server.server_port)] or
        len(h.headers.get_all('Content-Type',[]))!=1 or h.headers.get_all('Transfer-Encoding') or
        h.headers.get_content_type()!=('audio/wav' if audio else 'application/json') or
        len(h.headers.get_all('Content-Length',[]))!=1):
        return h.reply(403,{})
    try:
        length=h.headers['Content-Length']
        if not re.fullmatch('[0-9]{1,6}',length):raise ValueError()
        n=int(length)
        if n<1 or n>(700000 if audio else 200000):raise ValueError()
        raw=h.rfile.read(n)
        if len(raw)!=n:raise ValueError()
        if audio:
            tokens=h.headers.get_all('X-PageVM-Grant',[])
            if len(tokens)!=1:raise grants.Denied()
            result=listen(h.server,tokens[0],raw)
        else:
            body=decode(raw)
            with grants.gate:
                if h.path=='/task/grant':
                    result=(200,grants.issue(h.server,body))
                elif h.path=='/task/revoke':
                    result=(200,grants.revoke(h.server,body))
                else:
                    result=start(h.server,path,*parse_task(body))
    except grants.Denied:return h.reply(403,{})
    except (ValueError,TypeError,KeyError,RecursionError):return h.reply(400,{})
    return h.reply(*result)


def start(server,path,rows,voice,dsl,request_id,workflow,auto):
    """The grants gate covers authorization, durable reservation, and launch."""
    grant=grants.authorize(server,auto,dsl,rows,workflow)
    if not lock.acquire(False):return 409,{}
    lease=None
    worker_started=False
    response={'accepted':True}
    try:
        lease=executor.acquire(executor.AREA)
        if dsl is not None:
            job=executor.routed_job(request_id)
            out=executor.AREA/job
            out.mkdir(mode=0o700)  # Persistent replay protection for one immutable request.
            response.update(job=job,requestId=request_id,workflow=workflow)
            receipt=dict(job=job,status='running',stage='input',finished=[],count=len(rows),ms=0,
                         amountCents=sum(n for _,n in rows),rowsSHA256=executor.rows_digest(rows),
                         requestId=request_id,dsl=dsl,source='kiosk',workflow=workflow)
            executor.store(out/'result.json',receipt)
            executor.store(path,receipt)
        def launch():
            try:
                executor.execute(rows,voice_file=executor.SAMPLE if voice else None,
                                 desktop=True,source='kiosk',workflow=workflow,
                                 dsl=dsl,request_id=request_id,_lease=lease)
            except Exception:
                # The executor normally publishes a failed receipt. Preserve its exact stage.
                if dsl is not None:
                    try:
                        data=json.loads((out/'result.json').read_text())
                        if data.get('status')=='running':
                            data.update(status='failed',error='StartupFailed',verified=False)
                            executor.store(out/'result.json',data)
                    except (OSError,ValueError):pass
            finally:
                lease.close()
                lock.release()
        threading.Thread(target=launch,daemon=True).start()
        worker_started=True
        if grant is not None:
            grant.remaining-=1
            grant.spoken=()
            response["remaining"]=grant.remaining
    except (BlockingIOError,FileExistsError):return 409,{}
    except (OSError,RuntimeError,ValueError):return 503,{}
    finally:
        if not worker_started:
            if lease is not None:lease.close()
            lock.release()
    return 202,response
