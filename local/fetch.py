#!/usr/bin/env python3
"""Stage a private same-origin ZetaOffice mirror, on explicit request only."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(entry):
    url = entry["url"]
    if not url.startswith(("https://cdn.zetaoffice.net/zetaoffice_latest/",
                           "https://cdn.jsdelivr.net/npm/zetajs@1.2.0/source/")):
        raise ValueError(url)
    # CDN may force Brotli on .data and .wasm even without Accept-Encoding.
    with build_opener(NoRedirect).open(Request(url, headers={
        "Accept-Encoding": "gzip, identity"
    }), timeout=150) as response:
        payload = response.read(entry["bytes"] + 1)
        encoding = response.headers.get("Content-Encoding", "").lower()
    if encoding == "br":
        try:
            import brotli
        except ModuleNotFoundError:
            raise SystemExit("Ten serwer wymaga modułu brotli. Wykonaj python3 -m pip install brotli.")
        payload = brotli.decompress(payload)
    elif encoding == "gzip":
        payload = gzip.decompress(payload)
    return payload


def valid(payload, entry):
    return len(payload) == entry["bytes"] and hashlib.sha256(payload).hexdigest() == entry["sha256"]


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        handle.write(content)
        tmp = Path(handle.name)
    tmp.chmod(0o644)
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="published directory such as local")
    parser.add_argument("--check", action="store_true", help="verify existing installation offline")
    args = parser.parse_args()
    base = args.destination
    source = Path(__file__).with_name("assets.json").read_bytes()
    if not (base / "assets.json").is_file() or source != (base / "assets.json").read_bytes():
        raise SystemExit("Brak zgodnego assets.json. Wskaż właściwy katalog local tego wydania.")
    entries = json.loads(source)
    dest = base / "vendor"
    marker = dest / "ready.json"
    if not args.check:
        dest.mkdir(exist_ok=True)
        marker.unlink(missing_ok=True)
    for entry in entries:
        path = dest / entry["name"]
        if not path.is_file() or not valid(path.read_bytes(), entry):
            if args.check:
                raise SystemExit(f"Brak lub błąd SHA-256 dla {path}")
            print(f"Pobieram {path.name}", flush=True)
            data = download(entry)
            if not valid(data, entry):
                raise SystemExit(f"Błędny rozmiar lub SHA-256 pliku {path.name}. Przerwano.")
            atomic(path, data)
            del data
        print(f"OK  {path.name}  {entry['bytes']} B", flush=True)
    ready = {"sha256": entries[0]["sha256"]}
    if args.check:
        if not marker.is_file() or json.loads(marker.read_text()) != ready:
            raise SystemExit("Brak znacznika gotowości lub niezgodna wersja.")
    else:
        atomic(marker, (json.dumps(ready) + "\n").encode())


if __name__ == "__main__":
    main()
