"""Reproduce the PageVM profile using the pinned Moby baseline. Does not change the host."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import urllib.request

PIN = "8c7b0d245fcc96dcb12ded02e1c2a976933cda90"
SOURCE = f"https://raw.githubusercontent.com/moby/profiles/{PIN}/seccomp/default.json"
SHA = "3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406"
OUT = Path(__file__).with_name("seccomp-chromium.json")
USER, PID, NET = 0x10000000, 0x20000000, 0x40000000
NS_MASK = 0x7e020000
ARCHES = ["amd64", "arm64"]


def build(body):
    if sha256(body).hexdigest() != SHA:
        raise ValueError("Unexpected Moby source digest")
    profile = json.loads(body)
    assert profile["defaultAction"] == "SCMP_ACT_ERRNO"
    rules = profile["syscalls"]
    # No capability-conditional allow rule is needed with cap_drop ALL.
    rules[:] = [r for r in rules if not r.get("includes", {}).get("caps")]
    for rule in rules:
        rule.get("excludes", {}).pop("caps", None)
        if rule.get("excludes") == {}:
            del rule["excludes"]
    for flags in (USER, PID, USER | PID, USER | PID | NET):
        rules.append({
            "names": ["clone"], "action": "SCMP_ACT_ALLOW",
            "includes": {"arches": ARCHES},
            "args": [{"index": 0, "value": NS_MASK, "valueTwo": flags, "op": "SCMP_CMP_MASKED_EQ"}],
            "comment": "PageVM modification of Moby default for Chromium namespace sandbox",
        })
    rules.append({
        "names": ["unshare"], "action": "SCMP_ACT_ALLOW",
        "includes": {"arches": ARCHES},
        "args": [{"index": 0, "value": USER, "op": "SCMP_CMP_EQ"}],
        "comment": "PageVM Chromium may enter a new user namespace",
    })
    rules.append({
        "names": ["chroot"], "action": "SCMP_ACT_ALLOW",
        "includes": {"arches": ARCHES},
        "comment": "PageVM Chromium uses chroot in its own user namespace. No added container capabilities.",
    })
    allowed = {n for rule in rules if rule["action"] == "SCMP_ACT_ALLOW" for n in rule["names"]}
    assert allowed.isdisjoint({"setns", "mount", "bpf", "clone3"})
    assert all(r.get("args") for r in rules if {"clone", "unshare"}.intersection(r["names"]))
    return (json.dumps(profile, indent=2) + "\n").encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, help="Local copy of the exact pinned Moby default.json")
    cli.add_argument("--check", action="store_true", help="Verify without writing")
    a = cli.parse_args()
    if a.source:
        body = a.source.read_bytes()
    else:
        with urllib.request.urlopen(SOURCE, timeout=30) as resp:
            body = resp.read()
    generated = build(body)
    if a.check:
        if OUT.read_bytes() != generated:
            raise SystemExit("Generated profile differs from shipped one")
    else:
        OUT.write_bytes(generated)
    print(sha256(generated).hexdigest(), OUT.name)
