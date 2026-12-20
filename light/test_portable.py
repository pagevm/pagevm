"""Portable file tests. No web server or network needed."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import portable as p
else:
    import portable as p


class PortableTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.source = self.root / 'Odbiór zamówienia.html'
        self.body = '<script>document.title="Łódź"</script>\r\n'
        self.source.write_bytes(self.body.encode())
        self.base = p.make_package(self.source)

    def cli(self, *args):
        buf, err = StringIO(), StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            status = p.main(list(map(str, args)))
        return status, buf.getvalue(), err.getvalue()

    def test_roundtrip(self):
        self.assertEqual(self.base, dict(schema='pagevm.pageapp/1', name=self.source.stem,
            kind='html', content=self.body, sha256=hashlib.sha256(self.body.encode()).hexdigest()))
        data = p.encode_package(self.base)
        self.assertEqual(data, p.encode_package(p.read_package(data)))

    def test_types_and_bom(self):
        for suffix, kind in [('.HTM','html'),('.markdown','markdown'),('.Md','markdown'),
                             ('.TXT','text'),('.CSV','csv')]:
            source = self.root / ('dane' + suffix)
            source.write_bytes('ł,ż\n'.encode('utf-8-sig'))
            obj = p.make_package(source)
            self.assertEqual(obj['content'], 'ł,ż\n')
            self.assertEqual(obj['kind'], kind)

    def test_cli_inspect_only_metadata(self):
        target = self.root / 'plik.pageapp.json'
        self.assertEqual(self.cli('pack', self.source, '-o', target, '--name', 'Formularz')[0], 0)
        code, stdout, stderr = self.cli('inspect', target)
        self.assertEqual((code, stderr), (0,''))
        self.assertNotIn('content', json.loads(stdout))
        self.assertEqual(json.loads(stdout)['bytes'], len(self.body.encode()))
        self.assertEqual(json.loads(stdout)['name'], 'Formularz')
        if os.name == 'posix':
            self.assertEqual(target.stat().st_mode & 0o077, 0)

    def test_cli_exclusive_create(self):
        pth = self.root / 'wynik.pageapp.json'
        pth.write_bytes(b'old')
        self.assertEqual(self.cli('pack', self.source, '-o', pth)[0], 2)
        self.assertEqual(pth.read_bytes(), b'old')
        self.assertEqual(self.cli('pack', self.source, '-o', self.root / 'out.txt')[0], 2)

    def test_default_name(self):
        cwd = Path.cwd()
        try:
            os.chdir(self.root)
            self.assertEqual(self.cli('pack', self.source)[0], 0)
            self.assertTrue(Path(self.source.stem + p.SUFFIX).is_file())
            self.assertEqual(self.cli('pack', 'https://example.org/demo')[0], 0)
            self.assertTrue(Path('example.org' + p.SUFFIX).is_file())
        finally:
            os.chdir(cwd)

    def test_url_no_lookup(self):
        with patch('socket.getaddrinfo', side_effect=AssertionError):
            for url in ('https://example.org', 'https://www.debian.org:443/doc/',
                        'https://xn--bcher-kva.de/żółw'):
                obj = p.read_package(p.encode_package(p.make_package(url)))
                self.assertEqual((obj['kind'], obj['content']), ('url', url))

    def test_url_rules(self):
        for url in ('http://example.org', 'https://a.com/?api_key=1', 'https://a.com/#fragment',
                    'https://user@a.com', 'https://a.com:80', 'https://x.y.z', 'https://x.lan',
                    'https://a...org','https://127.0.0.1', 'https://[::1]', 'https://localhost',
                    'https://a.com\\x', 'https://foo.org/\n', 'https://foo.org/'+'a'*2048):
            with self.assertRaises(ValueError):
                p.make_package(url)

    def test_exact_schema(self):
        for change in (dict(content='zmiana'), dict(sha256=None), dict(name=''), dict(name='..'),
                       dict(name='../../abc'), dict(name='C:\\p'), dict(name='x'*81),
                       dict(name='\u202eść'), dict(schema='other'), dict(kind='exe'),
                       dict(content=None), dict(admin=True), dict(sha256='0'*64)):
            with self.assertRaises(ValueError):
                p.read_package(json.dumps(dict(self.base,**change)).encode())

    def test_reject_invalid_wire(self):
        cases = (b'', b'[]', b'{"a":1,"a":2}', b'null', b'\xff', b'0', b'['*2000+b']'*2000,
                 b'{"kind":"text",'+p.encode_package(self.base)[1:],
                 json.dumps(dict(self.base,content='\ud800')).encode())
        for data in cases:
            with self.assertRaises(ValueError):
                p.read_package(data)

    def test_limits(self):
        self.source.write_bytes(b'a'*p.MAX_CONTENT)
        self.assertEqual(len(p.make_package(self.source)['content']), p.MAX_CONTENT)
        self.source.write_bytes(b'a'*(p.MAX_CONTENT+1))
        with self.assertRaises(ValueError):
            p.make_package(self.source)
        with self.assertRaises(ValueError):
            p.read_package(b'x'*(p.MAX_PACKAGE+1))
        self.source.write_bytes(b'\\'*p.MAX_CONTENT)
        with self.assertRaises(ValueError):
            p.encode_package(p.make_package(self.source))

    def test_unsupported(self):
        for ext in ('.exe','.apk','.zip','.ps1','.app','.sh','.dll','.db'):
            with self.assertRaises(ValueError):
                p.make_package(self.root / ('native'+ext))
        for binary in (b'MZfake', b'\x7fELF', b'\x00', b'PK\x03\x04', b'\xfe\xff', b''):
            self.source.write_bytes(binary)
            with self.assertRaises(ValueError):
                p.make_package(self.source)

    def test_traversal(self):
        with self.assertRaises(ValueError):
            p.make_package(self.root / 'nested/..' / self.source.name)
        self.assertEqual(self.cli('pack', self.source,'-o',self.root/'bad/../x.pageapp.json')[0],2)

    @unittest.skipUnless(os.name=='posix','Unix links and FIFOs')
    def test_nonregular_and_parent_link(self):
        link = self.root / 'link.txt'
        link.symlink_to(self.source)
        folder = self.root / 'linked'
        folder.symlink_to(self.root, target_is_directory=True)
        fifo = self.root / 'pipe.txt'
        os.mkfifo(fifo)
        for obj in (link, folder/self.source.name, fifo):
            with self.assertRaises((ValueError, OSError)):
                p.make_package(obj)
        self.assertEqual(self.cli('pack', self.source,'-o',folder/'x.pageapp.json')[0],2)
        self.assertFalse((self.root/'x.pageapp.json').exists())


if __name__ == '__main__':
    unittest.main()
