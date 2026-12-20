"""Offline checks. Run 'python3 -B light/runner/test_web_ocr.py --bench' for real OCR."""
from __future__ import annotations

import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import web_ocr as web
else:
    import web_ocr as web


class Contract(unittest.TestCase):
    def test_exact_cents(self):
        for text, value in (("4 500,00 zł".removesuffix(" zł"),450000), ("4\u202f500.79",450079),
                            ("1\u00a0000,01",100001),("0,00\n",0)):
            self.assertEqual(web._amount(text),value)

    def test_ambiguous_scan_rejected(self):
        for text in ("", "45O,00", "45000", "-450,00", "450,00\n452,00", "450,0", "450,000"):
            with self.assertRaises(ValueError):
                web._amount(text)

    def test_input_validation(self):
        for label in ('=A1','+1','-1','@test','e;f','e\nf','"some"', '', ' abc '):
            with self.assertRaises(ValueError):
                web._csv([[label,100]],100)
        for value in (True, 1.5, '2', -20, 10**10):
            with self.assertRaises(ValueError):
                web._csv([["Test",value]],value)
        with self.assertRaises(ValueError):
            web._csv([["Test",10]],9)
        self.assertIn('Śruba;1,05',web._csv([['Śruba',105]],105))

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            (out/'total.png').write_text('preserve')
            with self.assertRaises(FileExistsError):
                web.visit(out,[['A',100]],100)
            self.assertEqual((out/'total.png').read_text(),'preserve')

    def test_subprocess_rejects_malformed_result(self):
        with patch.object(web.subprocess, "run", return_value=subprocess.CompletedProcess([],0,b"0.0")):
            with self.assertRaises(ValueError):
                web._ocr(b"test",1000)


def benchmark(target):
    samples=[]
    fixtures = [
        [["Obudowa",16020],["Sterownik",23040],["Zasilanie",5940]],
        [["Wydruk",30000],["Materiał",17941],["Złącza",392]],
        [["Transport",159260],["Instalacja",97043]],
        [["Pozycja "+str(i),1234] for i in range(35)],
        [["Napęd",0],["Wkład",1],["Część",14104]],
    ]
    for rows in fixtures:
        total=sum(v for _,v in rows)
        with tempfile.TemporaryDirectory(prefix="pv-ocr-") as td:
            result=web.visit(Path(td),rows,total)
            image=Path(td)/result['image']
            if (not result["ok"] or result["ocrCents"]!=total or result["amountCents"]!=total or
                result["imageSHA256"]!=hashlib.sha256(image.read_bytes()).hexdigest()):
                raise RuntimeError("Weryfikacja wyników OCR nie powiodła się.")
            result.pop("image")
            samples.append(result)
    report = {
        "ok":True,"platform":platform.system()+" "+platform.machine(),
        "method":"Five distinct fixtures. Each starts a fresh browser. Local PageVM HTML, UI-only edits and report click. Numeric crop of the rendered total read with Tesseract, compared with input and DOM. Images discarded after verification. Not a general OCR accuracy test.",
        "playwright":version("playwright"),
        "tesseract":subprocess.check_output(["tesseract","--version"],text=True).splitlines()[0],
        "passed":len(samples),
        "app_sha256":hashlib.sha256(web.APP.read_bytes()).hexdigest(),
        "median_ms":{k:statistics.median(s[k] for s in samples)
                     for k in ("elapsed_ms","launch_ready_ms","ocr_ms")},
        "samples":samples}
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print("OCR",report["passed"],report["median_ms"])


if __name__=="__main__":
    if sys.argv[1:]==["--bench"]:
        benchmark(Path(__file__).resolve().parents[1]/"bench/dev2/web-ocr.json")
    else:
        unittest.main()
