"""Linux wrapper for a trusted test command. Child RSS sums include shared pages."""
import json,os,resource,subprocess,sys,time
from pathlib import Path
import psutil

def main():
    if len(sys.argv)<4 or sys.argv[2]!='--':
        raise SystemExit('measure.py /tmp/resources.json -- python3 ...')
    dist=Path(sys.argv[1])
    start=time.monotonic()
    p=subprocess.Popen(sys.argv[3:])
    parent=psutil.Process(p.pid)
    samples=[]
    while p.poll() is None:
        rss=0;count=0
        try:
            for proc in [parent]+parent.children(recursive=True):
                try:
                    rss+=proc.memory_info().rss;count+=1
                except psutil.Error:pass
        except psutil.Error:pass
        samples.append([round(time.monotonic()-start,3),round(rss/2**20,2),count])
        time.sleep(.25)
    elapsed=time.monotonic()-start
    ru=resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu=ru.ru_utime+ru.ru_stime
    measured=[s[1] for s in samples if s[1]>0] or [0]
    dist.write_text(json.dumps(dict(exitCode=p.returncode,
        scope='Whole host test, including install/start, PHP, browser, test driver and verification. RSS double-counts shared pages. CPU uses wait accounting for terminated descendants.',
        seconds=round(elapsed,3),cpuSeconds=round(cpu,3),oneCorePercent=round(100*cpu/elapsed,2),
        maxSummedRssMiB=max(measured),meanSummedRssMiB=round(sum(measured)/len(measured),2),
        columns=['seconds','summedRssMiB','processes'],samples=samples),indent=2)+'\n')
    raise SystemExit(p.returncode)
if __name__=='__main__':main()
