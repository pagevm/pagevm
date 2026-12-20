"""Write a ZIP stream to stdout. Only completed, flat, regular downloads are eligible."""
from pathlib import Path
import os
import shutil
import stat
import sys
import zipfile


def export(folder, stream):
    count = 0
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as out:
        for path in sorted(folder.iterdir()):
            name = path.name
            if (name.startswith('.') or name.endswith(('.crdownload', '.part', '.tmp'))
                    or '\\' in name or ':' in name or not name.isprintable()
                    or not stat.S_ISREG(path.lstat().st_mode)):
                continue
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as src:
                before = os.fstat(src.fileno())
                if not stat.S_ISREG(before.st_mode):
                    continue
                with out.open(name, 'w') as dst:
                    shutil.copyfileobj(src, dst, 512 * 1024)
                after = os.fstat(src.fileno())
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise RuntimeError('Pobieranie wciąż trwa.')
            count += 1
    if not count:
        raise SystemExit('Brak ukończonych plików w Downloads.')


if __name__ == '__main__':
    export(Path.home() / 'Downloads', sys.stdout.buffer)
