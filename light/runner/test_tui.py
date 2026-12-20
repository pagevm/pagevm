"""Run python3 -B light/runner/test_tui.py [--benchmark] from the PageVM folder."""
import io
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

if __package__:
    from . import tui
else:
    import tui


@unittest.skipUnless(os.name == "posix", "Real PTY requires POSIX")
class Terminal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.trace = self.out / "terminal.txt"

    def test_roundtrip(self):
        result = tui.check(self.out, tui.SAMPLE, 45000)
        self.assertEqual(result["amountCents"], 45000)
        self.assertTrue(result["tty"])
        self.assertEqual(result["actions"], ["1", "2", "q"])
        self.assertEqual(self.trace.stat().st_mode & 0o077, 0)
        text = self.trace.read_text(encoding="utf-8")
        self.assertIn("Wybór > 1", text)
        self.assertIn("Wybór > 2", text)
        self.assertIn("Wybór > q", text)
        self.assertIn("1. Sterownik  230,40 zł", text)
        self.assertIn("Raport gotowy  450,00 zł", text)

    def test_wrong_expected_closes_child(self):
        with self.assertRaisesRegex(ValueError, "Suma z terminala"):
            tui.check(self.out, tui.SAMPLE, 44999)
        self.assertFalse(self.trace.exists())
        self.assertTrue(tui.check(self.out, [["Żółć", 0]], 0)["ok"])

    def test_examples_are_data_only(self):
        marker = self.out / "marker"
        label = f"$(touch {marker})"
        result = tui.check(self.out, [[label, 1]], 1)
        self.assertIn(label, self.trace.read_text(encoding="utf-8"))
        self.assertFalse(marker.exists())
        self.assertEqual(result["total"], 1)

    def test_control_codes_and_invalid_inputs(self):
        for rows in ([], [["A", -1]], [["A", True]], [["A", 10**10]],
                     [["A\n1", 0]], [["A\033[2J", 0]], [["A\u202eB", 0]],
                     [["A"]], [["X", 0]] * 2001):
            with self.assertRaises(ValueError):
                tui.check(self.out, rows, 0)
        self.assertFalse(self.trace.exists())

    def test_maximum_and_order(self):
        rows = [["Ź" * 100, 9999999999] for i in range(2000)]
        result = tui.check(self.out, rows, 19999999998000)
        self.assertEqual(result["rows"], 2000)
        self.assertLess(self.trace.stat().st_size, 2048)

    def test_existing_trace(self):
        self.trace.write_text("zachowaj", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            tui.check(self.out, tui.SAMPLE, 45000)
        self.assertEqual(self.trace.read_text(encoding="utf-8"), "zachowaj")

    def test_timeout_and_cleanup(self):
        with patch.object(tui, "TIMEOUT", 0):
            with self.assertRaises(TimeoutError):
                tui.check(self.out, tui.SAMPLE, 45000)
        self.assertFalse(self.trace.exists())

    def test_refuses_non_terminal(self):
        result = subprocess.run([sys.executable, "-B", tui.__file__], capture_output=True,
                                input=b"1\n2\nq\n", timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"wymaga terminala", result.stderr)


def benchmark():
    stats = io.StringIO()
    result = unittest.TextTestRunner(stream=stats, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Terminal))
    print(stats.getvalue())
    if not result.wasSuccessful() or result.skipped:
        raise SystemExit(1)
    runs = []
    for _ in range(12):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            data = tui.check(out, tui.SAMPLE, 45000)
            trace = (out / data["trace"]).read_text(encoding="utf-8")
            runs.append(data["elapsed_ms"])
    del data["elapsed_ms"]
    report = {
        "os": platform.system(), "arch": platform.machine(), "python": platform.python_version(),
        "kind": "POSIX PTY, automated fixed menu in a separate process, no shell",
        "scope": "Host. Includes row validation, Python startup, PTY interaction, process shutdown and terminal.txt. Excludes Docker and noVNC.",
        "tests_passed": result.testsRun, "warmup_ms": runs[0], "samples_ms": runs[1:],
        "median_ms": median(runs[1:]), "max_ms": max(runs[1:]),
        "verified_result": data, "sample_trace": trace.splitlines()
    }
    target = Path(__file__).resolve().parents[1] / "bench" / "dev2" / "tui.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Median {report['median_ms']} ms")


if __name__ == "__main__":
    if sys.argv[1:] == ["--benchmark"]:
        benchmark()
    else:
        unittest.main()
