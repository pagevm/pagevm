"""Install the pinned Vosk Polish model from HTTPS or a pre-fetched original ZIP."""
import argparse
import hashlib
from pathlib import Path
import shutil
import stat
import tempfile
import urllib.request
import zipfile

NAME = 'vosk-model-small-pl-0.22'
URL = f'https://alphacephei.com/vosk/models/{NAME}.zip'
DIGEST = 'c4cd16498ea544f446f9e9a55cbd602b71cfe5a2b6f2b0834d81e1b6fce15f0d'
MAX_ZIP = 72 * 1024**2
MAX_EXPANDED = 128 * 1024**2


def _obtain(path, archive):
    if archive is None:
        source = urllib.request.urlopen(URL, timeout=120)
    else:
        if not stat.S_ISREG(archive.lstat().st_mode):
            raise ValueError('Wymagany zwykły plik ZIP.')
        source = archive.open('rb')
    sha = hashlib.sha256()
    with source as src, path.open('xb') as out:
        if archive is None and not src.geturl().startswith('https://'):
            raise ValueError('Pobieranie wymaga HTTPS.')
        while data := src.read(1024**2):
            if out.tell()+len(data) > MAX_ZIP:
                raise ValueError('Przekroczony limit wielkości archiwum.')
            sha.update(data)
            out.write(data)
    if sha.hexdigest() != DIGEST:
        raise ValueError('Błędna suma SHA-256 oryginalnego ZIP Vosk PL.')


def _unpack(archive, target):
    size = 0
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            parts = info.filename.rstrip('/').split('/')
            if (not parts or parts[0] != NAME or any(p in ('','..','.') for p in parts)
                    or '\\' in info.filename or stat.S_ISLNK(info.external_attr >> 16)):
                raise ValueError('Nieprawidłowa ścieżka w modelu Vosk.')
            if info.is_dir():
                continue
            size += info.file_size
            if len(parts)<2 or size > MAX_EXPANDED:
                raise ValueError('Nieprawidłowy rozmiar danych Vosk.')
            dest = target.joinpath(*parts[1:])
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as src, dest.open('xb') as out:
                shutil.copyfileobj(src,out,length=262144)
    for name in ('am/final.mdl','conf/model.conf','graph/HCLr.fst','graph/Gr.fst'):
        if (target/name).stat().st_size == 0:
            raise ValueError('Niekompletny model Vosk.')


def install(target, archive=None):
    if target.exists() or target.is_symlink():
        raise FileExistsError('Użyj nowego katalogu dla modelu Vosk.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp)
        local = root/'model.zip'
        _obtain(local,archive)
        model = root/'model'
        _unpack(local,model)
        model.rename(target)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--target', type=Path, default=Path('/opt/model'))
    cli.add_argument('--archive', type=Path,
                     help='Lokalny oryginalny ZIP, np. dist/'+NAME+'.zip. Bez połączenia z internetem.')
    args = cli.parse_args()
    install(args.target, args.archive)
    print(NAME, DIGEST)
