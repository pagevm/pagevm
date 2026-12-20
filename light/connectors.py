"""PageVM connectors. Fixed metadata reads and optional text-only plan proposals."""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request


META = {
    "cotutorial": ("https://api.cotutorial.com/",),
    "personauth": ("https://personauth.com/.well-known/openid-configuration",),
    "lockerless": ("https://lockerless.com/api/v1/contract",
                   "https://api.lockerless.com/api/v1/contract"),
    "oqllm": ("https://api.oqllm.com/openapi.json",),
    "tellmesh": ("http://127.0.0.1:8788/health", "http://127.0.0.1:8788/capabilities")
}
PUBLIC = tuple(k for k in META if k != "tellmesh")
CHAT = "https://api.oqllm.com/v1/chat/completions"
APPS = ("sheet", "notes", "chart", "terminal")
ACTIONS = ("sum", "plot", "note", "speak")
TELL_QUERIES = {
    "process.view": "view://process/agent/{agent_id}/latest",
    "workflow.timeline": "view://workflow/{workflow_id}/timeline",
    "incident.explain": "view://incident/{incident_id}/explain",
}
COTUTORIAL = ("GET /v1/templates", "POST /v1/tutorials/plan", "POST /v1/tutorials/verify",
              "POST /v1/runs", "POST /mcp")
OQLLM = ("/v1/chat/completions", "/v1/speech/transcribe", "/v1/speech/synthesize")


class Rejected(Exception):
    """Only fixed, local error strings can be displayed."""


def require(condition, reason="Odrzucono niezgodną strukturę danych."):
    if not condition:
        raise Rejected(reason)


def _unique(items):
    result = {}
    for key, value in items:
        require(key not in result)
        result[key] = value
    return result


def _json(text):
    try:
        value = json.loads(text, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise Rejected("Nieprawidłowa odpowiedź JSON.") from None
    require(isinstance(value, dict))
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Rejected("Serwer zwrócił przekierowanie. Przerwano połączenie.")


def _request(url, body=None, key=None):
    if body is None:
        require(key is None and any(url in urls for urls in META.values()))
        limit = 2 << 20
    else:
        require(url == CHAT and key and isinstance(body, bytes))
        limit = 32768
    # Public GETs may use the host's network proxy. Disable it for both
    # authenticated POSTs and requests to the local TellMesh daemon.
    proxies = {} if key or url in META["tellmesh"] else None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies), _NoRedirect())
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json",
                                 "Accept-Encoding": "identity", "User-Agent": "PageVM-Connect/1"})
    if key:
        req.add_unredirected_header("Authorization", "Bearer " + key)
        req.add_header("Content-Type", "application/json")
    try:
        with opener.open(req, timeout=30 if key else 12) as response:
            require(response.status == 200 and response.geturl() == url)
            require(response.headers.get_content_type() == "application/json")
            raw = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        error.close()
        raise Rejected(f"HTTP {error.code}.") from None
    except (OSError, ValueError, http.client.HTTPException):
        raise Rejected("Błąd połączenia, TLS lub limitu czasu.") from None
    require(len(raw) <= limit, "Przekroczono limit odpowiedzi.")
    try:
        return _json(raw.decode("utf-8"))
    except UnicodeError:
        raise Rejected("Nieprawidłowe kodowanie odpowiedzi.") from None


def _version(data):
    require(isinstance(data, dict))
    version = data.get("version")
    require(isinstance(version, str) and re.fullmatch(r"[0-9]{1,6}(?:[.][0-9]{1,6}){2}", version))
    return version


def metadata(name):
    """Return a projection, never raw metadata or instructions supplied by a service."""
    data = [_request(url) for url in META[name]]
    first = data[0]
    if name == "personauth":
        issuer = "https://personauth.com"
        require(first.get("issuer") == issuer)
        for k, path in (("authorization_endpoint", "authorize"), ("token_endpoint", "token"),
                        ("userinfo_endpoint", "userinfo")):
            require(first.get(k) == issuer + "/oauth/" + path)
        methods = first.get("code_challenge_methods_supported")
        require(isinstance(methods, list) and "S256" in methods)
        return {"issuer": issuer, "pkce": "S256",
                "device": first.get("device_authorization_endpoint") == issuer + "/oauth/device"}
    if name == "lockerless":
        contracts = []
        for url, row in zip(META[name], data):
            require(row.get("service") == name and isinstance(row.get("operations"), list)
                    and row.get("schema") == "wellmanifest.nl-api-llm/api-manifest/v1")
            contracts.append({"url": url, "version": _version(row), "count": len(row["operations"])})
        return {"contracts": contracts, "same_version": contracts[0]["version"] == contracts[1]["version"]}
    if name == "cotutorial":
        require(first.get("service") == "api.cotutorial.com" and isinstance(first.get("endpoints"), list))
        return {"version": _version(first), "declared": [k for k in COTUTORIAL if k in first["endpoints"]]}
    if name == "oqllm":
        paths = first.get("paths")
        require(isinstance(paths, dict) and isinstance(first.get("openapi"), str))
        return {"version": _version(first.get("info")),
                "post": [k for k in OQLLM if isinstance(paths.get(k), dict)
                         and isinstance(paths[k].get("post"), dict)]}
    require(first.get("agent") == "hypervisor-dashboard" and type(first.get("ok")) is bool)
    rows = data[1].get("capabilities")
    require(isinstance(rows, list) and len(rows) <= 4096)
    recognized = set()
    for item in rows:
        require(isinstance(item, dict) and isinstance(item.get("id"), str))
        name_id = item["id"]
        if (name_id in TELL_QUERIES and item.get("uri") == TELL_QUERIES[name_id]
                and item.get("type") == "query" and item.get("side_effects") is False):
            recognized.add(name_id)
    return {"version": _version(first), "healthy": first["ok"], "queries": sorted(recognized)}


def validate_plan(plan):
    require(isinstance(plan, dict) and set(plan) == {"steps"})
    steps = plan["steps"]
    require(isinstance(steps, list) and 1 <= len(steps) <= 12)
    for step in steps:
        require(isinstance(step, dict))
        if step.get("op") == "open":
            require(set(step) == {"op", "app"} and step["app"] in APPS)
        else:
            require(set(step) == {"op"} and step["op"] in ACTIONS)
    return plan


def _goal(text):
    require(isinstance(text, str) and 1 <= len(text.strip()) <= 500 and len(text) <= 500,
            "Podaj od 1 do 500 znaków.")
    require(not any(unicodedata.category(c).startswith("C") for c in text),
            "Podaj jedną linię tekstu bez znaków sterujących.")
    return text.strip()


def local_plan(goal):
    names = {"arkusz": "sheet", "wykres": "chart", "notatnik": "notes", "terminal": "terminal"}
    operations = {"sum": "sum", "policz sumę": "sum", "oblicz sumę": "sum", "zsumuj": "sum",
                  "wykres": "plot", "narysuj wykres": "plot", "zrób wykres": "plot",
                  "zapisz notatkę": "note", "zapisz w notatniku": "note",
                  "odczytaj wynik": "speak", "przeczytaj wynik": "speak"}
    steps = []
    for part in re.split(r"\s*(?:[,;]|\bpotem\b|\bnastępnie\b|\bi\b)\s*", _goal(goal).casefold().rstrip(".")):
        if part.startswith("otwórz ") and part[7:] in names:
            steps.append({"op": "open", "app": names[part[7:]]})
        elif part in operations:
            steps.append({"op": operations[part]})
        else:
            raise Rejected("Nieznany krok lokalny. Przykłady znajdziesz w INTEGRACJE.md.")
    return validate_plan({"steps": steps})


def remote_plan(goal):
    goal = _goal(goal)
    key = os.getenv("PAGEVM_OQLLM_KEY", "")
    model = os.getenv("PAGEVM_OQLLM_MODEL", "")
    require(re.fullmatch(r"[!-~]{1,2048}", key)
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}", model)
            and model.lower() not in ("oqlos/system-one-router", "poa/v1") and "://" not in model,
            "Ustaw PAGEVM_OQLLM_KEY i PAGEVM_OQLLM_MODEL dla modelu tekstowego.")
    require(key not in goal and key not in model and not re.search(
        r"(?i)(https?://|@|bearer\s+|hasł[oae]|password|api[_ -]?key|token\s*[:=]|sk-|lk_(?:svc|cat)_)", goal),
        "Usuń odnośniki i potencjalnie poufne dane z treści celu.")
    instruction = (
        'Translate a Polish goal into a PageVM plan. Only output JSON {"steps":[...]}. '
        'Use 1 to 12 steps. Each step is {"op":"open","app":"sheet"} with app sheet, notes, chart '
        'or terminal, or a single op field with value sum (total), plot (chart), note (write summary) '
        'or speak (read summary). No other keys, external actions or tools. If unsupported return {}.'
    )
    body = json.dumps({"model": model, "messages": [
        {"role": "system", "content": instruction}, {"role": "user", "content": goal}],
        "max_tokens": 320, "temperature": 0, "stream": False, "timeout": 20}).encode()
    response = _request(CHAT, body, key)
    rows = response.get("choices")
    require("error" not in response and isinstance(rows, list) and len(rows) == 1)
    row = rows[0]
    require(isinstance(row, dict) and row.get("finish_reason") == "stop")
    msg = row.get("message")
    require(isinstance(msg, dict) and msg.get("role") == "assistant"
            and not any(k in msg for k in ("tool_calls", "function_call"))
            and isinstance(msg.get("content"), str))
    return validate_plan(_json(msg["content"]))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="./pagevm connect", allow_abbrev=False,
        description="Metadane i propozycje planu. Polecenie nie wykonuje planu.")
    sub = parser.add_subparsers(dest="action")
    meta = sub.add_parser("metadata", help="Pobierz metadane. all pomija lokalny TellMesh.")
    meta.add_argument("provider", choices=(*META, "all"))
    plan = sub.add_parser("plan", allow_abbrev=False, help="Wypisz plan JSON na stdout.")
    plan.add_argument("goal", help="Krótki opis bez sekretów. Domyślnie działa lokalnie.")
    plan.add_argument("--send", action="store_true", help="Wyślij tekst do OQLLM. Może być płatne.")
    args = parser.parse_args(argv)
    status = 0
    if args.action == "metadata":
        output = {}
        for name in (PUBLIC if args.provider == "all" else (args.provider,)):
            try:
                output[name] = metadata(name)
            except Rejected as error:
                output[name] = {"error": str(error)}
                status = 1
    elif args.action == "plan":
        try:
            output = (remote_plan if args.send else local_plan)(args.goal)
        except Rejected as error:
            print(str(error), file=sys.stderr)
            return 2
    else:
        output = {"metadata": META, "planning": {"local": True, "remote_opt_in": CHAT,
                   "apps": APPS, "ops": ("open", *ACTIONS), "max_steps": 12}}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
