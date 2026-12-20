"""Regression cases for archive storage. No network or dependency installation."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

if __package__:
    from . import compact
else:
    import compact


class CompactTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/'source with space.zip'
        self.out=self.root/'out.pvmstore'
        self.restored=self.root/'back.zip'

    def seed(self):
        with zipfile.ZipFile(self.src,'x') as z:
            for name,mode,data,how in [
                    ('pagevm/',0o40755,b'',0),
                    ('pagevm/run.sh',0o100755,b'echo OK\n',8),
                    ('pagevm/żółć.txt',0o100640,b'echo OK\n',0),
                    ('pagevm/other',0o100644,b'\0AA' * (100<<10),8)]:
                i=zipfile.ZipInfo(name)
                i.create_system=3
                i.external_attr=mode << 16
                z.writestr(i,data,compress_type=how)

    def test_roundtrip(self):
        self.seed()
        data=compact.transform('compact',self.src,self.out)
        self.assertEqual(data['entries'],4)
        self.assertEqual(data['unique_payloads'],3)
        compact.transform('restore',self.out,self.restored)
        with zipfile.ZipFile(self.src) as src,zipfile.ZipFile(self.restored) as dst:
            self.assertEqual(src.namelist(),dst.namelist())
            for i,j in zip(src.infolist(),dst.infolist()):
                self.assertEqual(i.external_attr>>16,j.external_attr>>16)
                self.assertEqual(i.compress_type,j.compress_type)
                self.assertEqual(src.read(i),dst.read(j))

    def test_refuse_overwrite(self):
        self.seed()
        self.out.write_bytes(b'old')
        with self.assertRaises(FileExistsError):
            compact.transform('compact',self.src,self.out)
        self.assertEqual(self.out.read_bytes(),b'old')
        with self.assertRaises(FileExistsError):
            compact.transform('compact',self.src,self.src)

    def test_path_rules(self):
        for name in ['a/../b','/x','C:/x','a\\x','./x','x/./x','x//y',
                     'x/con.txt','Folder./x','file\0name','NUL','x/t. ','x/aux']:
            with self.subTest(name=name),self.assertRaises(ValueError):
                compact.valid_name(name)

    def test_collision(self):
        for a,b in [('f','F'),('f','f/g'),('g/e','G'),('f','f/'),('ó','ó')]:
            with self.subTest(a=a,b=b):
                with zipfile.ZipFile(self.src,'w') as z:
                    z.writestr(a,b'X')
                    z.writestr(b,b'Y')
                with self.assertRaises(ValueError):
                    compact.transform('compact',self.src,self.out)
                self.assertFalse(self.out.exists())

    def test_no_links_and_no_elevated_modes(self):
        for mode in [0o120777,0o106755,0o60755]:
            i=zipfile.ZipInfo('link')
            i.create_system=3
            i.external_attr=mode << 16
            with zipfile.ZipFile(self.src,'w') as z:
                z.writestr(i,b'path')
            with self.assertRaises(ValueError):
                compact.transform('compact',self.src,self.out)

    def test_bad_zip_cli(self):
        self.src.write_bytes(b'broken')
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as er:
            compact.main(['compact',str(self.src),str(self.out)])
        self.assertEqual(er.exception.code,1)
        self.assertFalse(self.out.exists())

    def test_budget(self):
        self.seed()
        for limit in ['MAX_INDEX','MAX_TOTAL','MAX_MEMBER','COUNT','MAX_ARCHIVE']:
            with self.subTest(limit=limit),patch.object(compact,limit,2),self.assertRaises(ValueError):
                compact.transform('compact',self.src,self.out)
        self.assertFalse(self.out.exists())

    def test_altered_archive(self):
        self.seed()
        compact.transform('compact',self.src,self.out)
        bad=self.root/'altered'
        for action in ('extra','remove','bad_digest','path','tamper','oversize','bad_mode'):
            with self.subTest(modification=action):
                with zipfile.ZipFile(self.out) as src,zipfile.ZipFile(bad,'w') as dst:
                    doc=json.loads(src.read(compact.INDEX))
                    row=doc['entries'][1]
                    key='blobs/'+row['sha256']
                    if action=='extra':
                        dst.writestr('extra',b'unexpected')
                    if action=='bad_digest':
                        row['sha256']='1'*64
                    if action=='path':
                        row['name']='../escape'
                    if action=='oversize':
                        row['size']=compact.MAX_MEMBER+1
                    if action=='bad_mode':
                        row['mode']=0o4777
                    dst.writestr(compact.INDEX,json.dumps(doc))
                    for s in src.namelist():
                        if s==compact.INDEX or (s==key and action=='remove'):
                            continue
                        text=src.read(s)
                        dst.writestr(s,b'?'*len(text) if action=='tamper' and s==key else text)
                with self.assertRaises(ValueError):
                    compact.transform('restore',bad,self.restored)
                self.assertFalse(self.restored.exists())


def measure(source, directory):
    """Use one warm-up and three timed CLI trials, with no extraction."""
    import hashlib
    import platform
    import statistics
    import subprocess
    import sys
    import time

    def digest(p):
        h=hashlib.sha256()
        with p.open('rb') as f:
            while block:=f.read(262144):
                h.update(block)
        return h.hexdigest()

    original=digest(source)
    runs=[]
    for repeat in range(4):
        with tempfile.TemporaryDirectory(prefix='pvmstore-bench-',dir=directory) as tmp:
            root=Path(tmp)
            store=root/'archive.pvmstore'
            target=root/'restored.zip'
            values={}
            for act,a,b in [('compact',source,store),('restore',store,target)]:
                t=time.perf_counter()
                raw=subprocess.check_output([sys.executable,'-B',compact.__file__,act,a,b])
                values[act+'_seconds']=round(time.perf_counter()-t,3)
                rec=json.loads(raw)
                if not rec['verified']:
                    raise ValueError('Weryfikacja zakończona błędem')
                values[act+'_bytes']=rec['output_bytes']
            values['zip_sha256_equal']=digest(target)==original
            values['store_sha256']=digest(store)
            runs.append(values)
    return dict(python=platform.python_version(),input_sha256=original,
                implementation_sha256=digest(Path(compact.__file__)),warmup=runs[0],
                samples=runs[1:],median_seconds={k:statistics.median(r[k+'_seconds']
                    for r in runs[1:]) for k in ['compact','restore']})


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--measure':
        print(json.dumps(measure(Path(sys.argv[2]),Path(sys.argv[3])),indent=2))
    else:
        unittest.main()
