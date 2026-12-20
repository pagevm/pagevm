"""Drive a fresh private PageVM tab. Verify the total from an image with Tesseract."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

APP = Path(__file__).resolve().parents[2] / "PageVM.html"


def _csv(rows, expected):
    if not isinstance(rows,(list,tuple)) or not 1 <= len(rows) <= 2000:
        raise ValueError("Arkusz przyjmuje od 1 do 2000 pozycji.")
    total = 0
    buf = ["Kategoria;Kwota"]
    for row in rows:
        if not isinstance(row,(list,tuple)) or len(row) != 2:
            raise ValueError("Oczekiwano par nazwa i kwota.")
        label, cents = row
        if not isinstance(label,str) or not 1 <= len(label.strip()) <= 100 or re.search(
                r'^[=+@-]|[;"\x00-\x1f\x7f-\x9f]', label.strip()) or label != label.strip():
            raise ValueError("Niedozwolony format nazwy w arkuszu.")
        if type(cents) is not int or not 0 <= cents < 10**10:
            raise ValueError("Kwota poza zakresem arkusza.")
        total += cents
        buf.append(f"{label};{cents//100},{cents%100:02d}")
    if type(expected) is not int or total != expected:
        raise ValueError("Suma danych wejściowych jest niespójna.")
    csv = "\n".join(buf)
    if len(csv.encode('utf-16-le')) // 2 > 200000:
        raise ValueError("Przekroczony limit tekstu arkusza.")
    return csv


def _amount(raw):
    text = re.sub(r"[ \u00a0\u202f]", "", raw.strip())
    m = re.fullmatch(r"([0-9]{1,12})[.,]([0-9]{2})", text)
    if not m:
        raise ValueError("Nie można jednoznacznie odczytać kwoty.")
    return int(m[1])*100 + int(m[2])


def _ocr(png, deadline):
    """Restrict the subprocess to the captured pixels. No expected amount is passed."""
    cmd = ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "7",
           "-c", "tessedit_char_whitelist=0123456789.,"]
    result = subprocess.run(cmd, input=png, capture_output=True, timeout=deadline/1000,
                            env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    if result.returncode:
        raise RuntimeError("Tesseract nie odczytał obrazu. Sprawdź pakiet eng i TESSDATA_PREFIX.")
    return _amount(result.stdout.decode("utf-8"))


def _capture(page):
    # The browser only identifies the frame occupied by digits. Do not copy
    # their text into a new canvas and do not give OCR the expected string.
    node = page.locator("#total")
    node.evaluate("node => node.scrollIntoView({block:'center', behavior:'instant'})")
    clip = node.evaluate("""node => {
        const t=node.firstChild, end=t.textContent.lastIndexOf('z');
        if (end < 1) throw Error('Nieznany format waluty');
        const r=document.createRange();
        r.setStart(t,0); r.setEnd(t,end);
        const box=r.getBoundingClientRect();
        return {x:box.x-4,y:box.y-7,width:box.width+4,height:box.height+14};
    }""")
    return page.screenshot(type="png",clip=clip,animations="disabled")


def visit(out: Path, rows: list[list[str,int]], expected: int) -> dict:
    """Open our fixed local HTML, enter data, run the report, and verify DOM + pixels."""
    start = time.perf_counter()
    csv = _csv(rows,expected)
    target = Path(out)/"total.png"
    if target.exists() or target.is_symlink():
        raise FileExistsError("Wynik OCR już istnieje.")
    if not APP.is_file() or APP.is_symlink():
        raise ValueError("Wymagany plik PageVM.html w katalogu wydania.")
    if not shutil.which("tesseract"):
        raise RuntimeError("Wymagany Tesseract z pakietem eng.")
    from playwright.sync_api import sync_playwright
    visible = os.environ.get("PAGEVM_WEB_VISIBLE") == "1"
    timeout = int(os.environ.get("PAGEVM_TIMEOUT_MS","45000"))
    if not 1000 <= timeout <= 900000:
        raise ValueError("Ustaw PAGEVM_TIMEOUT_MS od 1000 do 900000 ms.")
    args = ["--disable-gpu","--disable-dev-shm-usage","--disable-background-networking",
            "--disable-component-update","--disable-sync","--disable-extensions",
            "--window-position=0,0","--window-size=1160,680"]
    exe = os.environ.get("PAGEVM_CHROMIUM") or None
    blocked, page_errors = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=exe, headless=not visible, args=args,
                                     chromium_sandbox=True, timeout=timeout)
        try:
            version = browser.version
            context = browser.new_context(viewport={"width":1140,"height":620},
                          offline=True, locale="pl-PL", reduced_motion="reduce",
                          service_workers="block", accept_downloads=False)
            def only_local(route):
                if route.request.url == APP.as_uri():
                    route.continue_()
                else:
                    blocked.append(route.request.resource_type)
                    route.abort()
            context.route("**/*", only_local)
            page = context.new_page()
            page.set_default_timeout(timeout)
            page.on("pageerror",lambda e:page_errors.append(type(e).__name__))
            page.goto(APP.as_uri())
            page.wait_for_selector("body[data-ready=true]")
            ready = time.perf_counter()
            page.click("#edit")
            page.fill("#csv",csv)
            page.click("#accept")
            page.wait_for_selector("#dialog", state="hidden")
            total = _amount(page.locator("#total").inner_text().removesuffix("zł"))
            if total != expected or page.locator("#surface tbody tr").count() != len(rows):
                raise ValueError("Wynik arkusza nie odpowiada wejściu.")
            capture = _capture(page)
            scan = time.perf_counter()
            alt = False
            try:
                optical = _ocr(capture,timeout)
            except ValueError:
                optical = None
            if optical != total:
                # A second visual pass changes *only* typography, never the number.
                alt = True
                page.add_style_tag(content=(
                    "#total{font:400 39px/1.3 'DejaVu Sans Mono',monospace!important;"
                    "letter-spacing:1px!important;color:black!important;background:white!important;}"))
                capture = _capture(page)
                optical = _ocr(capture,timeout)
            scanned = time.perf_counter()
            if optical != total:
                raise ValueError("Kwoty OCR i arkusza różnią się. Wstrzymano zadanie.")
            page.click("#demo")
            page.wait_for_selector("#summary")
            n = page.locator("#reportGraph > div").count()
            msg = page.locator("#summary").inner_text().partition(" zł.")[0]
            if n != min(len(rows),5) or not msg.startswith("Łączne wydatki wynoszą "):
                raise ValueError("Nie znaleziono oczekiwanego raportu i wykresu.")
            if _amount(msg.removeprefix("Łączne wydatki wynoszą ")) != total:
                raise ValueError("Raport zawiera inną kwotę.")
            if blocked or page_errors:
                raise RuntimeError("Strona zgłosiła błąd lub zażądała zewnętrznego zasobu.")
            context.close()
        finally:
            browser.close()
    with open(
            target,"xb",opener=lambda path,flags:os.open(path,flags,0o600)) as f:
        f.write(capture)
    return dict(ok=True, amountCents=total,total=total,ocrCents=optical,rows=len(rows),
                chartBars=n,chromium=version,chromiumSandboxRequested=True,visible=visible,
                pageErrors=0,blockedRequests=0,image=target.name,ocrEngine="Tesseract eng",
                imageSHA256=hashlib.sha256(capture).hexdigest(),ocrSecondPass=alt,
                launch_ready_ms=round((ready-start)*1000,3),
                ocr_ms=round((scanned-scan)*1000,3),
                elapsed_ms=round((time.perf_counter()-start)*1000,3))
