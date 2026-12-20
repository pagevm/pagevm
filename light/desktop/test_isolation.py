"""Regression cases for the runtime isolation report. No real process changes."""
import tempfile
from pathlib import Path
import unittest
import json
from isolation import report

class Probe(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.add(1)
        self.add(2,child=True)

    def add(self,pid,profile='chromium',child=False,extra='',uid=10001,filters=None,depth=None):
        d=self.root/str(pid)
        d.mkdir(exist_ok=True)
        args=['chromium','--user-data-dir=/home/pagevm/.config/'+profile,'https://unlogged.invalid']
        if child:args.append('--type=renderer')
        if extra:args.append(extra)
        (d/'comm').write_text('chromium\n')
        (d/'cmdline').write_bytes(('\0'.join(args)+'\0').encode())
        filters=(2 if child else 1) if filters is None else filters
        depth=(2 if child else 1) if depth is None else depth
        (d/'status').write_text(f'Uid: {uid} {uid} {uid} {uid}\nNSpid: '+('3 '*depth)+f'\nSeccomp_filters: {filters}\nNoNewPrivs: 1\nSeccomp: 2\nCapEff: 0000000000000000\n')

    def test_stricter_and_nested(self):
        self.add(3,'inner')
        self.add(4,'inner',True)
        r=report(self.root)
        self.assertTrue(r['ok'])
        self.assertEqual(set(r['profiles']),{'kiosk','browser'})
        self.assertNotIn('unlogged',json.dumps(r))

    def test_unprotected_browser(self):
        self.add(1,extra='--no-sandbox')
        self.assertFalse(report(self.root)['ok'])

    def test_missing_renderer_filter(self):
        self.add(2,child=True,filters=1)
        self.assertFalse(report(self.root)['ok'])

    def test_missing_namespace(self):
        self.add(2,child=True,depth=1)
        self.assertFalse(report(self.root)['ok'])

    def test_title_and_parent_chain(self):
        self.add(3)
        for pid,parent,kind in [(3,1,'zygote'),(2,3,'renderer')]:
            p=self.root/str(pid)
            (p/'cmdline').write_bytes(('chromium --type='+kind+'\x00'*32).encode())
            with (p/'status').open('a') as f:
                f.write(f'PPid: {parent}\n')
        self.assertTrue(report(self.root)['ok'])

    def test_refuse_privileged_uid(self):
        self.add(1,uid=0)
        self.assertFalse(report(self.root)['ok'])

    def test_empty(self):
        self.assertFalse(report(self.root/'none')['ok'])


if __name__=='__main__':
    unittest.main()
