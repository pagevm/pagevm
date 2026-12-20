#!/usr/bin/env python3
"""Live end-to-end browser verification against production https://pagevm.com/local/.

Installs PageVM Local + ZetaOffice + Vosk PL online from https://pagevm.com/,
restarts the same isolated Chromium profile strictly offline, runs Polish voice
autonomy (`ODS + PDF` and `Odmowa`), inspects generated ODS/PDF artifacts, and
verifies manual plan review returns after revoking autonomy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import zipfile

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]
LOCAL_APP = REPO_ROOT / "local"
DEFAULT_OUT = Path(__file__).resolve().with_name("pagevm-com-e2e.json")
DEFAULT_ROWS = [("Obudowa", 16020), ("Sterownik", 23040), ("Zasilanie", 5940)]
OFFICE_DSL = ["CALC ODS", "WRITER PDF"]


def check(ok: bool, reason: object) -> None:
    if not ok:
        raise AssertionError(reason)


def ms(since: float) -> float:
    return round(1000.0 * (time.perf_counter() - since), 2)


def sha256_hex(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def wait_ready(page, selector: str, timeout: int = 180000) -> None:
    deadline = time.monotonic() + (timeout / 1000.0)
    started = time.monotonic()
    last_status = None
    combined = selector + ", #retry:not([hidden])"
    while True:
        remaining_ms = int((deadline - time.monotonic()) * 1000)
        if remaining_ms <= 0:
            raise TimeoutError(f"Timed out after {timeout}ms waiting for {selector} (last status: {last_status})")
        try:
            page.wait_for_selector(combined, timeout=min(15000, remaining_ms))
            break
        except PlaywrightTimeoutError:
            try:
                cur_status = page.inner_text("#status").strip()
            except Exception:
                cur_status = None
            if cur_status and cur_status != last_status:
                last_status = cur_status
                print(f"[status] {time.monotonic() - started:.1f}s {cur_status}", flush=True)
            if time.monotonic() >= deadline:
                raise
    if page.is_visible("#retry"):
        raise RuntimeError(page.inner_text("#status"))


def verify_downloads(page, dl_dir: Path, proof: dict) -> list[dict]:
    with page.expect_download() as grab:
        page.locator('#r-files a[download$=".json"]').click()
    received = json.loads(grab.value.path().read_bytes())
    check(received == proof, "Downloaded PageVM-wynik.json differs from active receipt")

    checked = []
    cents = int(proof["amountCents"])
    total_comma = f"{cents // 100},{cents % 100:02d}"
    for item in proof["completed"]:
        check(item.get("verified"), item)
        if item.get("step") == "TOTAL SHOW":
            continue
        name = item["name"]
        check(re.fullmatch(r"PageVM-(?:writer|calc)\.(?:ods|xlsx|pdf|odt|docx)", name) is not None, name)
        with page.expect_download() as grab:
            page.locator(f'#r-files a[download="{name}"]').click()
        dest = dl_dir / name
        grab.value.save_as(dest)
        raw = dest.read_bytes()
        check(sha256_hex(raw) == item["sha256"] and len(raw) == item["bytes"], name)
        if dest.suffix == ".pdf":
            check(raw.startswith(b"%PDF-"), name)
            text = subprocess.check_output(["pdftotext", str(dest), "-"], text=True, timeout=15)
            check(total_comma in text.replace(".", ","), (name, text[:300]))
        elif dest.suffix == ".ods":
            with zipfile.ZipFile(dest) as archive:
                check(archive.testzip() is None, name)
                content_root = ET.fromstring(archive.read("content.xml"))
                text = "".join(content_root.itertext())
                cells = [c for c in content_root.iter() if c.tag.endswith("}table-cell")]
                sums = [
                    (c.get("{urn:oasis:names:tc:opendocument:xmlns:office:1.0}value"), v)
                    for c in cells
                    for k, v in c.attrib.items()
                    if k.endswith("}formula")
                ]
                check(
                    any("SUM(" in formula and round(float(val) * 100) == cents for val, formula in sums if val),
                    (name, sums),
                )
        else:
            raise AssertionError(f"Unexpected suffix: {name}")
        check(all(label in text for label, _ in DEFAULT_ROWS), (name, text[:300]))
        checked.append({"name": name, "bytes": len(raw), "sha256": item["sha256"]})
    check(len(checked) == len([s for s in proof["dsl"] if s != "TOTAL SHOW"]), checked)
    return checked


def run_e2e(base_url: str, out_path: Path) -> dict:
    grammar = json.loads((LOCAL_APP / "grammar.json").read_text(encoding="utf-8"))
    expected_model_sha = sha256_hex((LOCAL_APP / "route.onnx").read_bytes())
    target_host = urlsplit(base_url).hostname
    tmp_root = REPO_ROOT / ".subactor" / "recovery" / "live-e2e-tmp"
    if tmp_root.exists():
        shutil.rmtree(tmp_root)
    profile_dir = tmp_root / "profile"
    dl_dir = tmp_root / "downloads"
    profile_dir.mkdir(parents=True)
    dl_dir.mkdir(parents=True)

    data: dict = {
        "url": base_url,
        "offline": False,
        "via_service_worker": False,
        "external": [],
        "errors": [],
        "request_failures": [],
        "install_warnings": [],
        "ok": False,
    }
    flags = [
        "--disable-dev-shm-usage",
        "--disable-features=BackForwardCache",
        "--disable-background-networking",
    ]
    executable = os.environ.get("PAGEVM_CHROMIUM", "/usr/bin/google-chrome")

    def launch_ctx(pw, *, offline: bool):
        ctx = pw.chromium.launch_persistent_context(
            str(profile_dir),
            viewport={"width": 1400, "height": 900},
            executable_path=executable,
            chromium_sandbox=True,
            offline=offline,
            accept_downloads=True,
            args=flags,
        )

        def on_request(req):
            if req.url.startswith(("http:", "https:")):
                host = urlsplit(req.url).hostname
                if host != target_host and host not in data["external"]:
                    data["external"].append(host)

        def on_request_failed(req):
            failure = (req.failure or "unknown") if isinstance(req.failure, str) else str(req.failure)
            if "ERR_ABORTED" in failure:
                return
            msg = f"{req.url}: {failure}"[:250]
            print(f"[requestfailed] {msg}", flush=True)
            data["request_failures"].append(msg)

        ctx.on("request", on_request)
        ctx.on("requestfailed", on_request_failed)
        ctx.on("page", lambda p: p.on("pageerror", lambda e: data["errors"].append(str(e)[:250])))
        ctx.on(
            "console",
            lambda m: data["errors"].append(m.text[:250])
            if m.type == "error"
            and not any(tok in m.text for tok in ("QObject", "QRect(", "unsupported syscall: __syscall_mprotect"))
            else None,
        )
        return ctx

    try:
        with sync_playwright() as pw:
            print("Phase 1: online install from", base_url, flush=True)
            with launch_ctx(pw, offline=False) as ctx:
                data["browser"] = ctx.browser.version
                page = ctx.new_page()
                page.set_default_timeout(600000)

                def goto_with_retry(target_url: str) -> None:
                    for nav_attempt in range(3):
                        try:
                            page.goto(target_url, wait_until="domcontentloaded")
                            return
                        except Exception as exc:
                            if nav_attempt < 2 and "ERR_NETWORK_CHANGED" in str(exc):
                                data["install_warnings"].append(f"goto attempt {nav_attempt + 1}: {exc}")
                                data["errors"] = [e for e in data["errors"] if "ERR_NETWORK_CHANGED" not in e]
                                data["request_failures"] = [
                                    r for r in data["request_failures"] if "ERR_NETWORK_CHANGED" not in r
                                ]
                                print(f"Retrying page.goto after transient ERR_NETWORK_CHANGED: {exc}", flush=True)
                                time.sleep(2)
                                continue
                            raise

                started = time.perf_counter()
                goto_with_retry(base_url)
                check(page.url.rstrip("/") == f"https://{target_host}/local", f"Unexpected landing URL: {page.url}")
                est = page.evaluate("async () => navigator.storage?.estimate ? await navigator.storage.estimate() : null")
                if est and est.get("quota"):
                    data["storage_quota_mb"] = round(est["quota"] / (1024 * 1024), 1)
                    print("Origin storage quota (MB):", data["storage_quota_mb"], flush=True)
                for attempt in range(5):
                    try:
                        wait_ready(page, "#local:not([hidden]), body[data-ready=writer]", timeout=300000)
                        if page.locator("body[data-ready=writer]").count() == 0:
                            page.click("#local")
                            wait_ready(page, "body[data-ready=writer]", timeout=600000)
                        break
                    except Exception as exc:
                        err_text = str(exc)
                        retry_visible = False
                        try:
                            retry_visible = page.is_visible("#retry")
                        except Exception:
                            retry_visible = False
                        if attempt < 4 and (
                            retry_visible
                            or "ERR_NETWORK_CHANGED" in err_text
                            or "Execution context was destroyed" in err_text
                        ):
                            data["install_warnings"].append(f"attempt {attempt + 1}: {err_text}")
                            data["errors"] = [e for e in data["errors"] if "ERR_NETWORK_CHANGED" not in e]
                            data["request_failures"] = [
                                r for r in data["request_failures"] if "ERR_NETWORK_CHANGED" not in r
                            ]
                            print(f"Retrying online install (attempt {attempt + 1}/5): {err_text}", flush=True)
                            if retry_visible:
                                try:
                                    page.click("#retry")
                                except Exception:
                                    goto_with_retry(f"https://{target_host}/local/")
                            else:
                                goto_with_retry(f"https://{target_host}/local/")
                            time.sleep(2)
                            continue
                        raise
                data["install_writer_ms"] = ms(started)
                print("Installed Writer online in", data["install_writer_ms"], "ms", flush=True)

            print("Phase 2: offline Service Worker restart", flush=True)
            with launch_ctx(pw, offline=True) as ctx:
                page = ctx.new_page()
                page.set_default_timeout(180000)
                started = time.perf_counter()
                resp = page.goto(f"https://{target_host}/local/", wait_until="domcontentloaded")
                check(resp is not None and resp.from_service_worker, "Navigation did not come from Service Worker")
                check(page.evaluate("crossOriginIsolated && !navigator.onLine"), "Offline or crossOriginIsolated missing")
                wait_ready(page, "body[data-ready=writer]", timeout=180000)
                data["offline_writer_ms"] = ms(started)
                data["offline"] = True
                data["via_service_worker"] = True
                print("Booted Writer offline via SW in", data["offline_writer_ms"], "ms", flush=True)

                print("Phase 3: offline voice autonomy (ODS + PDF and Odmowa)", flush=True)
                page.wait_for_timeout(1200)
                page.click("#r-toggle")
                page.click("#auto-open")
                page.locator("#auto-files").set_checked(True)
                page.locator("#auto-voice").set_checked(True)
                page.fill("#auto-limit", "4")
                page.fill("#auto-max", "500")
                page.fill("#auto-rows", "3")
                page.click("#auto-grant")
                page.locator("#auto-stop").wait_for(state="visible", timeout=8000)

                before_receipt = page.locator("#assistant").get_attribute("data-receipt")
                page.evaluate("""() => {
                    const st = document.querySelector('#r-status');
                    window._observedKinds = [];
                    window._kindObs = new MutationObserver(() => _observedKinds.push(st.dataset.kind));
                    _kindObs.observe(st, {attributes: true, childList: true});
                }""")
                started_job = time.perf_counter()
                page.click("#auto-demo-office")
                page.wait_for_function(
                    """() => _observedKinds.some(k => ['verified', 'failed', 'planned'].includes(k))
                    && ['verified', 'failed', 'planned'].includes(document.querySelector('#r-status').dataset.kind)""",
                    timeout=180000,
                )
                office_ms = ms(started_job)
                kinds = page.evaluate("() => { _kindObs.disconnect(); return _observedKinds; }")
                status_kind = page.locator("#r-status").get_attribute("data-kind")
                check("planned" not in kinds and not page.is_visible("#r-run"), ("Unexpected plan gate", kinds))
                check(status_kind == "verified", ("Expected verified", status_kind, page.inner_text("#r-status")))

                after_receipt = page.locator("#assistant").get_attribute("data-receipt")
                check(after_receipt and after_receipt != before_receipt, "Missing new receipt")
                proof = json.loads(after_receipt)
                check(proof.get("engine") == "local" and proof.get("verified") is True, proof)
                check(proof.get("dsl") == OFFICE_DSL, proof)
                check(proof.get("amountCents") == 45000, proof)
                check(proof.get("modelSHA256") == expected_model_sha, proof.get("modelSHA256"))
                speech = (proof.get("autonomy") or {}).get("speech") or {}
                check(speech.get("backend") == "vosk-wasm-pl", speech)
                check(grammar["phrases"].get(speech.get("transcript")) == speech.get("command"), speech)

                checked_files = verify_downloads(page, dl_dir, proof)
                data["demo_office"] = {
                    "ui_ms": office_ms,
                    "transcript": speech.get("transcript"),
                    "backend": speech.get("backend"),
                    "speech_ms": speech.get("ms"),
                    "dsl": proof["dsl"],
                    "amountCents": proof["amountCents"],
                    "modelSHA256": proof["modelSHA256"],
                    "checked_files": checked_files,
                }
                print("Verified demo_office in", office_ms, "ms:", checked_files, flush=True)

                # Odmowa sample
                page.evaluate("""() => {
                    const st = document.querySelector('#r-status');
                    window._observedKinds = [];
                    window._kindObs = new MutationObserver(() => _observedKinds.push(st.dataset.kind));
                    _kindObs.observe(st, {attributes: true, childList: true});
                }""")
                page.click("#auto-demo-deny")
                page.wait_for_function(
                    """() => _observedKinds.some(k => ['verified', 'failed', 'planned'].includes(k))
                    && ['verified', 'failed', 'planned'].includes(document.querySelector('#r-status').dataset.kind)""",
                    timeout=90000,
                )
                deny_kind = page.locator("#r-status").get_attribute("data-kind")
                deny_msg = page.inner_text("#r-status")
                check(deny_kind == "failed", (deny_kind, deny_msg))
                check(page.locator("#assistant").get_attribute("data-receipt") == after_receipt, "Receipt changed on denial")
                data["denied_voice"] = {"status": deny_kind, "message": deny_msg}
                print("Verified denied_voice refusal:", deny_msg, flush=True)

                # Revoke autonomy -> manual plan gate returns
                page.click("#auto-stop")
                page.locator("#auto-stop").wait_for(state="hidden", timeout=8000)
                page.click("#r-plan")
                page.locator("#r-run").wait_for(state="visible", timeout=8000)
                check(page.locator("#r-status").get_attribute("data-kind") == "planned", "Manual review missing after revoke")
                data["manual_after_revoke"] = True

            check(not data["external"], f"Unexpected external hosts: {data['external']}")
            check(not data["errors"], f"Console/page errors: {data['errors']}")
            data["ok"] = True
            return data
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://pagevm.com/")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    res = run_e2e(args.url, args.out)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
