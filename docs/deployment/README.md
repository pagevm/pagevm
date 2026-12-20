# Publikacja `https://pagevm.com/` przez Plesk (`prototypowanie.pl`)

**Data wdrożenia:** 2026-12-20  
**Wydanie:** PageVM Local + Plesk `0.17.0` (`v0.17.0`)  
**Host Plesk:** `https://prototypowanie.pl:8443` (Plesk Obsidian `18.0.83`, IP `217.160.250.222`, domena ID `543`)

## Zastosowana konfiguracja produkcyjna

- **Aktywny `www_root`:** `/var/www/vhosts/pagevm.com/releases/0.17.0/pagevm/plesk/httpdocs` (poprzednie wydanie `releases/0.17.0-dev.4/pagevm/plesk/httpdocs` i początkowy `httpdocs` zachowane na serwerze)
- **Źródło paczki na serwerze:** `PageVM-Plesk-0.17.0.zip` (`147 118 923 B`, SHA-256 `eee45024d2c606559ebb3b1cfd1e5f6b9985083ab40a4d1cd038bd679e0c0fe5`)
- **Weryfikacja na serwerze przed przełączeniem docrootu:** `php bin/verify.php --all` → `OK • SHA-256 • 344 plików • Vosk PL • lokalna kopia silnika`
- **Dyrektywy nginx (`Apache & nginx Settings`):** zawartość [plesk/nginx.conf](../../plesk/nginx.conf) (w tym kompresja `gzip on` dla JS/CSS/JSON/SVG/WASM/octet-stream, z wyłączeniem `application/gzip`) zapisana przez sesję panelu Plesk (`additionalNginxSettings`, normalizacja wcięć — SHA-256 odczytu `645f2b544d885659a4e44f4e6e6b1f5351a085948320de69cdb05063fea2aba7`, znormalizowany SHA-256 `df9fd992e049e2737c80c93bc408add98bfd22098fb13ccfeb03fb5c4c13fea2` == oczekiwany, `nginxProxyMode=true`, `nginxServeStatic=false`).
- **Kontrola kompresji HTTP (`cotutorial.plesk_panel probe-http` z `Accept-Encoding: gzip, br`):**
  - `https://pagevm.com/local/vendor/vosk.js` → `HTTP 200`, `content-encoding: gzip`, `vary: Accept-Encoding`, nagłówki COOP/COEP/CORP zachowane.
  - `https://pagevm.com/local/vendor/soffice.wasm` → `HTTP 200`, `content-encoding: gzip`, `vary: Accept-Encoding`, nagłówki COOP/COEP/CORP zachowane.
  - `https://pagevm.com/local/vendor/pl-0.22.tar.gz` → `HTTP 200`, `application/gzip`, `compressed: false` (`53 162 934 B`, brak podwójnej kompresji).
- **Certyfikat TLS:** Let's Encrypt (`YR2`), SAN `DNS:pagevm.com`, `DNS:www.pagevm.com`, ważny do `Mar 17 18:43:27 2027 GMT`.
- **Autorytatywny DNS:** Cloudflare (`apollo.ns.cloudflare.com`, `rita.ns.cloudflare.com`) → `217.160.250.222`.

## Dowody weryfikacji CoTutorial i przeglądarki

- **Scenariusz OQL:** [pagevm-com-plesk.oql](pagevm-com-plesk.oql)
- **Skompilowany przewodnik:** [pagevm-com-plesk.tutorial.json](pagevm-com-plesk.tutorial.json) (`Plan SHA-256: f127e20bffbbe6efe87a5f9858980ecf204a32f1761fd3df5d9168979e9f88da`)
- **Zweryfikowany receipt (`14/14` kroków):** [pagevm-com-plesk.receipt.json](pagevm-com-plesk.receipt.json) (`cotutorial receipt verify` → `digestMatches=True schemaMatches=True steps=14`)
- **Zaobserwowane nagłówki i zasoby HTTPS:**
  - `GET https://pagevm.com/` → `HTTP/2 302`, `location: /local/`
  - `GET https://pagevm.com/local` → `HTTP/2 308`, `location: /local/`
  - `GET https://pagevm.com/local/` → `HTTP/2 200`, `cross-origin-opener-policy: same-origin`, `cross-origin-embedder-policy: require-corp`, `cross-origin-resource-policy: same-origin`, `x-content-type-options: nosniff`, `x-frame-options: DENY`
  - `GET https://pagevm.com/local/vendor/ready.json` → `HTTP/2 200` (`5143e5354f470b87f86ba272bcfef857bd13e6f07b59666e48a7ccb89643cd77`)
  - `HEAD https://pagevm.com/local/vendor/soffice.wasm` → `HTTP/2 200`, `application/wasm`, `161667499` B
  - `HEAD https://pagevm.com/local/vendor/soffice.data` → `HTTP/2 200`, `99520604` B
  - `HEAD https://pagevm.com/local/vendor/pl-0.22.tar.gz` → `HTTP/2 200`, `application/gzip`, `53162934` B, brak `Content-Encoding`
  - `HEAD https://pagevm.com/local/vendor/vosk.js` → `HTTP/2 200`, `5804767` B
  - `HEAD https://pagevm.com/local/route.onnx` → `HTTP/2 200`, `application/octet-stream`, `285546` B
  - `HEAD https://www.pagevm.com/` → `HTTP/2 301`, `location: https://pagevm.com/`
  - `HEAD https://pagevm.com/local/sw.js` → `HTTP/2 200`, `application/javascript; charset=utf-8` (`3932` B)
  - `HEAD https://pagevm.com/local/router.mjs` → `HTTP/2 200`, `application/javascript; charset=utf-8` (`9323` B)
  - `HEAD https://pagevm.com/local/manifest.webmanifest` → `HTTP/2 200`, `application/manifest+json` (`429` B)
  - `GET https://pagevm.com/.htaccess` → `404`
- **Kontrola w headless Chrome (CDP):**
  - `https://pagevm.com/local/` → tytuł `PageVM · Biuro w przeglądarce`, `window.crossOriginIsolated === true`, `SharedArrayBuffer` dostępny, `fetch('/local/vendor/ready.json')` → `200`.
  - Live test routera ONNX (`https://pagevm.com/local/notices.txt` + `./router.mjs`): model `PageVM-DSL-RNN-1` (SHA-256 `4fd9eea6bb8a3fb7d21cd4543a22c4c510dc0852417520de996b37a83b7550ee`), `plan("Zapisz arkusz ODS, potem utwórz dokument PDF", [["A",30],["B",4]], "local")` → `dsl: ["CALC ODS", "WRITER PDF"]`, `amountCents: 34`, `initMs: 226.81`, `planningMs: 238.66`, `changedRowsRejected: true`.

### Pełny test E2E online i offline w Chrome (`verify_live_e2e.py`)

Zautomatyzowana weryfikacja na żywo przeciwko `https://pagevm.com/` (`0.17.0`) za pomocą [verify_live_e2e.py](verify_live_e2e.py) (raport JSON: [pagevm-com-e2e.json](pagevm-com-e2e.json), przeglądarka `/usr/bin/google-chrome` `157.0.8103.78`, `storage_quota_mb`: `10240.0`, `external: []`, `errors: []`, `request_failures: []`, `install_warnings: []`, bez wyciszania `QRect`/`__syscall_mprotect` w teście dzięki filtrowi `Module.printErr` w `app.js`):

- **Instalacja online (`https://pagevm.com/` → `/local/`, `#local`):** rejestracja Service Workera z raportem postępu (`Instaluję vendor/pl-0.22.tar.gz (2/4)…`), pobranie (z kompresją `gzip`) i zapis pakietu lokalnego Vosk PL + ONNX + ZetaOffice WebAssembly w pamięci witryny (`install_writer_ms`: `102850.84` ms — ok. `3.7x` szybciej niż `378920.33` ms przed włączeniem `gzip`).
- **Restart offline (`offline=True`) tego samego profilu:** nawigacja obsłużona przez Service Worker (`via_service_worker: true`), `crossOriginIsolated && !navigator.onLine`, gotowość Writer w `8383.04` ms (`offline_writer_ms`).
- **Autonomia głosowa offline (`#auto-demo-office`):** backend `vosk-wasm-pl` (`speech_ms`: `5203.97` ms, `ui_ms`: `8643.03` ms), transkrypcja `"komputer zapisz arkusz i przygotuj dokument koniec"`, plan `["CALC ODS", "WRITER PDF"]`, suma `450,00` (`amountCents`: `45000`, `modelSHA256`: `4fd9eea6bb8a3fb7d21cd4543a22c4c510dc0852417520de996b37a83b7550ee`), potwierdzony pobrany `PageVM-wynik.json` oraz oba wygenerowane dokumenty:
  - `PageVM-calc.ods`: `11971` B, SHA-256 `d5847f8bc71ea90b6a30c7257a0b1d4e8216e8efb9301aad84f28423c756dda5` (poprawny ZIP + XML `SUM()` = `45000` + wszystkie 3 wiersze).
  - `PageVM-writer.pdf`: `13423` B, SHA-256 `8f8883688f77d553f966261142c585bbfd00f6c08783c16626729aef9a24401d` (nagłówek `%PDF-`, `pdftotext` potwierdził `450,00` i wszystkie 3 wiersze).
- **Odmowa fail-closed (`#auto-demo-deny`):** `status: "failed"`, komunikat `"Nie rozpoznano pełnej dozwolonej frazy."`, bez zmiany paragonu (`#assistant[data-receipt]`).
- **Cofnięcie autonomii (`#auto-stop`):** przywrócenie ręcznego przeglądu planu (`#r-plan` / `#r-run`, `manual_after_revoke: true`).

## Rollback

Poprzedni katalog `/var/www/vhosts/pagevm.com/httpdocs` został zachowany bez zmian. Przywrócenie poprzedniego `www_root`:

```sh
lockerless exec --name plesk-runtime --origin https://prototypowanie.pl:8443 --field api_key --as PLESK_KEY -- \
  curl -fsS -X PUT -H "X-API-Key: $PLESK_KEY" -H "Content-Type: application/json" \
  -d '{"hosting_type":"virtual","hosting_settings":{"www_root":"httpdocs"}}' \
  https://prototypowanie.pl:8443/api/v2/domains/543
```
