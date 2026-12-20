"""CLI verifier regression tests, with synthetic damage only in a temporary copy."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]

def run():
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)
        # Exclude the optional large mirror. The public server tests cover that separately.
        shutil.copytree(ROOT/'plesk',target/'plesk',ignore=shutil.ignore_patterns('vendor','__pycache__'))
        (target/'bin').mkdir()
        for rel in ('bin/verify.php','SHA256SUMS'):
            shutil.copyfile(ROOT/rel,target/rel)
        # Keep speech mandatory. Only the six office entries are optional here.
        site=target/'plesk/httpdocs/local'
        (site/'vendor').mkdir()
        speech=('vosk.js','pl-0.22.tar.gz')
        for filename in speech:
            rel=Path('plesk/httpdocs/local/vendor')/filename
            shutil.copyfile(ROOT/rel,target/rel)
        manifest=target/'SHA256SUMS'
        manifest.write_bytes(b''.join(line for line in manifest.read_bytes().splitlines(True)
            if b'  plesk/httpdocs/local/vendor/' not in line or line.strip().rsplit(b'/',1)[-1].decode() in speech))
        cases=[]
        def check(name,valid=False):
            r=subprocess.run(['php','-n','bin/verify.php'],cwd=target,capture_output=True,timeout=60)
            if r.returncode != (0 if valid else 1):
                raise RuntimeError(name+': '+r.stderr.decode(errors='replace')[:240])
            cases.append(name)
        check('initial',True)
        model=site/'route.onnx'
        model.rename(target/'saved.onnx')
        check('missing')
        model.write_bytes(b'changed')
        check('changed')
        model.unlink()
        (target/'saved.onnx').rename(model)
        extra=site/'foreign.txt'
        extra.write_text('untracked')
        check('foreign')
        extra.unlink()
        ready=site/'vendor/ready.json'
        ready.write_text('{}')
        check('incomplete_mirror')
        ready.unlink()
        for rel in ('vendor/vosk.js','vendor/pl-0.22.tar.gz','grammar.json','demo-deny.wav'):
            asset=site/rel
            asset.rename(target/'saved')
            check('missing_'+asset.name)
            asset.write_bytes(b'tampered')
            check('changed_'+asset.name)
            asset.unlink()
            (target/'saved').rename(asset)
        hidden_voice=b'  plesk/httpdocs/local/vendor/vosk.js'
        original=manifest.read_bytes()
        manifest.write_bytes(b''.join(line for line in original.splitlines(True) if hidden_voice not in line))
        check('speech_outside_manifest')
        manifest.write_bytes(original)
        hidden=target/'plesk/httpdocs/.htaccess'
        hidden.unlink()
        check('missing_hidden_file')
        shutil.copyfile(ROOT/'plesk/httpdocs/.htaccess',hidden)
        manifest=target/'SHA256SUMS'
        original=manifest.read_bytes()
        manifest.write_bytes(original+original.splitlines(True)[0])
        check('manifest_duplicate')
        manifest.write_bytes(original)
        check('restored',True)
        return {'ok':True,'checks':cases}

if __name__=='__main__':
    print(json.dumps(run()))
