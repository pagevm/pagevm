"""Offline checks. Run test_office_uno.py --bench to measure real UNO."""
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

if __package__:
    from . import office_uno as office
else:
    import office_uno as office


class Contract(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.out = Path(td.name)

    def test_bad_rows(self):
        for rows, value in (([], 0), ([['A', True]], 1), ([['A', -1]], -1),
                            ([['A', .01]], 1), ([['A\x00', 1]], 1),
                            ([['A', 1]], True), ([['A', 1]]*2001, 2001),
                            ([['A', 10**10]], 10**10)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                office.produce(self.out, rows, value)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_sum_mismatch(self):
        with self.assertRaises(ValueError):
            office.produce(self.out, [['Róża', 120]], 121)

    def test_existing_file_survives(self):
        p = self.out/'ledger.ods'
        p.write_bytes(b'old')
        with self.assertRaises(FileExistsError):
            office.produce(self.out, [['A', 120]], 120)
        self.assertEqual(p.read_bytes(), b'old')

    def test_reject_unsafe_timeout(self):
        with patch.dict(os.environ, PAGEVM_UNO_TIMEOUT='9999'):
            with self.assertRaises(ValueError):
                office.produce(self.out, [['A', 1]], 1)

    def test_missing_python(self):
        with patch.dict(os.environ, PAGEVM_UNO_PYTHON=str(self.out/'absent')):
            with self.assertRaises(FileNotFoundError):
                office.produce(self.out, [['A', 1]], 1)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_failed_worker_creates_no_documents(self):
        with patch.dict(os.environ, PAGEVM_UNO_PYTHON=sys.executable,
                        PAGEVM_SOFFICE=str(self.out/'absent'), PAGEVM_UNO_LOCAL='0'):
            with self.assertRaises(RuntimeError):
                office.produce(self.out, [['A', 1]], 1)
        self.assertEqual(list(self.out.iterdir()), [])


def verify_result(out, rows, total, result):
    assert result['ok'] and result['amountCents'] == total and result['calcReadBack']
    assert result['writerReadBack'] and result['pdfHeader']
    assert sorted(f.name for f in out.iterdir()) == sorted(office.OUTPUTS)
    assert all(not (out/f).stat().st_mode & 0o077 for f in office.OUTPUTS)
    with zipfile.ZipFile(out/'ledger.ods') as book:
        root = ET.fromstring(book.read('content.xml'))
        key = '{urn:oasis:names:tc:opendocument:xmlns:table:1.0}formula'
        formulae = [el.attrib[key] for el in root.iter() if key in el.attrib]
        assert len(formulae) == 1 and 'SUM(' in formulae[0]
        all_text = ''.join(root.itertext())
        assert all(label in all_text for label,_ in rows)
    with zipfile.ZipFile(out/'report.odt') as doc:
        text = ''.join(ET.fromstring(doc.read('content.xml')).itertext())
        assert all(label in text for label,_ in rows)
    if shutil.which('pdftotext'):
        text = subprocess.check_output(['pdftotext',str(out/'report.pdf'),'-'], timeout=20)
        assert f'{total//100},{total%100:02d}'.encode() in text
        return True
    return False


def bench():
    cases = [
        [['Obudowa',16020],['Sterownik',23040],['Zasilanie',5940]],
        [['=2+2',1],['<Materiał> & detale',80],['Płytka',918]],
        [['Usługa A',5000000],['Montaż',21990],['Próba',0]],
    ]
    samples=[]
    for rows in cases:
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            total=sum(x[1] for x in rows)
            result=office.produce(out,rows,total)
            result.update(pdfText=verify_result(out, rows, total, result),
                          bytes={name:(out/name).stat().st_size for name in office.OUTPUTS},
                          formulaCount=1, privateFiles=True)
            samples.append(result)
    return dict(ok=True, os=platform.system(), machine=platform.machine(),
                method='New UNO worker and profile per trial. No initial sample discarded. External verification excluded from elapsedMs.',
                elapsedMedianMs=statistics.median(s['elapsedMs'] for s in samples), trials=samples)


if __name__ == '__main__':
    if sys.argv[1:] == ['--bench']:
        print(json.dumps(bench(), indent=2))
    else:
        unittest.main()
