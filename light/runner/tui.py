"""PageVM ledger TUI. Run the file in a terminal to try the sample menu."""
from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time
import unicodedata

PROMPT = "Wybór > "
SAMPLE = [["Obudowa", 16020], ["Sterownik", 23040], ["Zasilanie", 5940]]
LIMIT = 32768
TIMEOUT = 45.0


def _validate(items):
    if not isinstance(items, (list, tuple)) or not 1 <= len(items) <= 2000:
        raise ValueError("Oczekiwano od 1 do 2000 pozycji.")
    checked = []
    for row in items:
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise ValueError("Nieprawidłowy wiersz.")
        name, amount = row
        if not (isinstance(name, str) and name.strip() and len(name) <= 100
                and all(unicodedata.category(c) not in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in name)):
            raise ValueError("Nieprawidłowa etykieta w terminalu.")
        if type(amount) is not int or not 0 <= amount < 10**10:
            raise ValueError("Kwota powinna być nieujemną liczbą groszy.")
        checked.append((name, amount))
    return checked


def _format(cents):
    return f"{cents // 100},{cents % 100:02d} zł"


def _menu(items):
    """This process receives the rows but never the expected total."""
    if not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
        raise RuntimeError("Program wymaga terminala.")
    rows = _validate(items)
    print("PageVM  /  Kontrola wydatków")
    print("[1] Podlicz    [2] Przygotuj raport    [q] Zakończ")
    total = None
    while True:
        choice = input(PROMPT).strip().lower()
        if choice == "q":
            print("Zamknięto.")
            return
        if choice == "1":
            total = sum(v for _, v in rows)
            print(f"Liczba pozycji  {len(rows)}")
            print(f"Suma  {_format(total)}")
        elif choice == "2" and total is not None:
            print("Raport wydatków  /  największe pozycje")
            for n, (label, amount) in enumerate(sorted(rows, key=lambda x: -x[1])[:5], 1):
                print(f"{n}. {label}  {_format(amount)}")
            print(f"Raport gotowy  {_format(total)}")
        elif choice == "2":
            print("Najpierw podlicz wydatki.")
        else:
            print("Wybierz 1, 2 lub q.")


def _read(fd, deadline, *, eof=False):
    data = bytearray()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError("Terminal przekroczył limit czasu.")
        try:
            chunk = os.read(fd, 4096)
        except OSError as exc:
            if exc.errno != errno.EIO:
                raise
            chunk = b""  # Linux signals PTY closure as EIO.
        if not chunk:
            if not eof:
                raise RuntimeError("Terminal zakończył pracę przed wyświetleniem menu.")
            break
        data.extend(chunk)
        if len(data) > LIMIT:
            raise RuntimeError("Zbyt długa odpowiedź terminala.")
        if not eof and data.endswith(("\n" + PROMPT).encode()):
            break
    return data.decode("utf-8").replace("\r\n", "\n")


def _drive(fd, child, expected, count, deadline):
    screen = _read(fd, deadline)
    if not screen.startswith("PageVM  /  Kontrola wydatków\n"):
        raise RuntimeError("Nieznany ekran startowy.")
    os.write(fd, b"1\n")
    subtotal = _read(fd, deadline)
    match = re.search(r"\nLiczba pozycji  (\d+)\nSuma  (\d+),(\d{2}) zł\n", subtotal)
    if not match or int(match[1]) != count:
        raise RuntimeError("Brak wyniku kontroli liczby pozycji.")
    actual = int(match[2]) * 100 + int(match[3])
    if actual != expected:
        raise ValueError("Suma z terminala nie zgadza się z oczekiwaną kwotą.")
    os.write(fd, b"2\n")
    report = _read(fd, deadline)
    if not report.endswith(f"\nRaport gotowy  {_format(actual)}\n{PROMPT}"):
        raise RuntimeError("Brak potwierdzenia zakończenia raportu.")
    os.write(fd, b"q\n")
    closed = _read(fd, deadline, eof=True)
    if child.wait(timeout=max(0.1, deadline-time.monotonic())) != 0 or "Zamknięto." not in closed:
        raise RuntimeError("Błąd zamykania terminala.")
    return actual, screen + subtotal + report + closed


def check(out: Path, rows: list[list[str, int]], expected: int) -> dict:
    """Perform a bounded interaction with our fixed terminal program. No shell."""
    if os.name != "posix":
        raise RuntimeError("Terminal wymaga systemu POSIX lub profilu Docker.")
    if type(expected) is not int or expected < 0:
        raise ValueError("Oczekiwano sumy w groszach.")
    started = time.monotonic()
    checked = _validate(rows)
    dest = Path(out) / "terminal.txt"
    with tempfile.TemporaryFile() as f:
        f.write(json.dumps(checked, ensure_ascii=False).encode("utf-8"))
        f.seek(0)
        master, slave = os.openpty()
        try:
            try:
                child = subprocess.Popen(
                    [sys.executable, "-I", "-B", "-X", "utf8", "-u", str(Path(__file__).resolve()),
                     "--ledger-fd", str(f.fileno())],
                    pass_fds=(f.fileno(),), stdin=slave, stdout=slave, stderr=slave,
                    env={"LC_ALL": "C.UTF-8", "TERM": "dumb", "PATH": os.defpath},
                    start_new_session=True,
                )
            finally:
                os.close(slave)
            try:
                amount, trace = _drive(master, child, expected, len(checked), started + TIMEOUT)
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
        finally:
            os.close(master)
    with open(dest, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
        stream.write(trace)
    return dict(ok=True, total=amount, amountCents=amount, rows=len(checked), tty=True,
                actions=["1", "2", "q"], trace=dest.name,
                elapsed_ms=round((time.monotonic() - started) * 1000, 3))


if __name__ == "__main__":
    try:
        if len(sys.argv) == 1:
            _menu(SAMPLE)
        elif len(sys.argv) == 3 and sys.argv[1] == "--ledger-fd" and sys.argv[2].isdecimal():
            with os.fdopen(int(sys.argv[2]), "rb") as source:
                _menu(json.loads(source.read(2_000_000)))
        else:
            raise ValueError("Użyj python3 light/runner/tui.py w terminalu.")
    except (EOFError, RuntimeError, ValueError, OSError, KeyboardInterrupt) as exc:
        sys.exit(str(exc) or 1)
