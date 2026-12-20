# AGENTS.md — pagevm/pagevm

Follow `/home/tom/github/AGENTS.md` and `.governance/manifest.json`.

- Any modification to files tracked in `SHA256SUMS` (`local/`, `plesk/`, `bin/verify.php`, `README.md`, etc.) must keep `local/sw.js`/`local/app.js` synchronized with `plesk/httpdocs/local/` and update the corresponding lines in `SHA256SUMS`.
- Run verification checks after edits:
  - `php bin/verify.php --all`
  - `sha256sum -c SHA256SUMS --quiet`
  - `python3 -B plesk/tests/check_integrity.py`
  - `PAGEVM_CHROMIUM=/usr/bin/google-chrome python3 -B plesk/tests/sw_voice.py`
  - `PAGEVM_CHROMIUM=/usr/bin/google-chrome python3 -B plesk/tests/onnx_browser.py`
  - `wellman check`
- Post-deploy live browser E2E against `https://pagevm.com/` is in `docs/deployment/verify_live_e2e.py`.
