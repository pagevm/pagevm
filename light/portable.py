"""Portable PageVM single-file inputs. This module does not run code or fetch URLs."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata
from urllib.parse import urlsplit

SCHEMA = 'pagevm.pageapp/1'
SUFFIX = '.pageapp.json'
MAX_CONTENT = 1 << 20
MAX_PACKAGE = 2 << 20
KINDS = {'.html': 'html', '.htm': 'html', '.md': 'markdown',
         '.markdown': 'markdown', '.txt': 'text', '.csv': 'csv'}
_FIELDS = ('schema', 'name', 'kind', 'content', 'sha256')
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')


def _url(value: str) -> str:
    """Validate a bookmark only. Never resolve or connect to its target."""
    if (len(value) > 2048 or any(c in value for c in '\\?#')
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError('Skrót wymaga czystego adresu HTTPS bez zapytania i fragmentu.')
    parsed = urlsplit(value)
    host = parsed.hostname or ''
    labels = host.split('.')
    if (parsed.scheme != 'https' or not parsed.netloc.isascii()
            or parsed.netloc.lower() not in {host, host + ':443'}
            or len(host) > 253 or len(labels) < 2
            or not all(_LABEL.fullmatch(s) for s in labels)
            or not re.fullmatch(r'(?:[a-z]{2,63}|xn--[a-z0-9-]+)', labels[-1])
            or labels[-1] in {'local', 'localhost', 'internal', 'invalid', 'lan',
                              'test', 'home', 'example', 'onion', 'arpa', 'corp'}):
        raise ValueError('Użyj HTTPS z nazwą domeny, bez danych logowania i bez IP.')
    return host


def _validate(obj: dict) -> dict:
    if (not isinstance(obj, dict) or set(obj) != set(_FIELDS)
            or not all(isinstance(s, str) for s in obj.values())
            or obj['schema'] != SCHEMA or obj['kind'] not in {*KINDS.values(), 'url'}):
        raise ValueError('Nieprawidłowy format lub typ paczki PageVM.')
    name, body = obj['name'], obj['content']
    if (not 1 <= len(name) <= 80 or name.strip() != name or name in {'.', '..'}
            or any(c in '/\\:' or unicodedata.category(c) in {'Cc','Cf','Cs','Zl','Zp'} for c in name)):
        raise ValueError('Wybierz nazwę do 80 znaków bez ścieżki i znaków sterujących.')
    data = body.encode('utf-8')
    if not data or len(data) > MAX_CONTENT:
        raise ValueError('Zawartość powinna mieć od 1 bajtu do 1 MiB w UTF-8.')
    if (data.startswith((b'MZ', b'\x7fELF', b'PK\x03\x04'))
            or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', body)):
        raise ValueError('Wykryto dane binarne lub plik programu. Wyeksportuj dokument UTF-8 albo HTML.')
    if obj['kind'] == 'url':
        _url(body)
    if obj['sha256'] != hashlib.sha256(data).hexdigest():
        raise ValueError('Suma SHA-256 nie zgadza się z zawartością.')
    return {field: obj[field] for field in _FIELDS}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Powtórzone pole JSON.')
    return result


def read_package(data: bytes) -> dict:
    """Untrusted bytes only. No path access, URL retrieval or HTML evaluation."""
    if not isinstance(data, bytes) or len(data) > MAX_PACKAGE:
        raise ValueError('Limit rozmiaru paczki to 2 MiB.')
    try:
        return _validate(json.loads(data.decode('utf-8'), object_pairs_hook=_unique))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('Oczekiwano prawidłowej paczki JSON w UTF-8.') from exc


def encode_package(obj: dict) -> bytes:
    data = (json.dumps(_validate(obj), ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    if len(data) > MAX_PACKAGE:
        raise ValueError('Po zakodowaniu JSON paczka przekracza 2 MiB.')
    return data


@contextmanager
def _parent(path: Path):
    if not path.name or '..' in path.parts or '\x00' in str(path):
        raise ValueError('Podaj ścieżkę do pojedynczego pliku bez segmentów ..')
    if os.name == 'nt':
        if (str(path).startswith(('\\\\', '//')) or (path.drive and not path.root)
                or any(':' in part or Path(part).is_reserved() or part.endswith((' ', '.'))
                       for part in path.parts[bool(path.anchor):])):
            raise ValueError('Wybierz lokalny plik poza ścieżkami specjalnymi Windows.')
        for part in path.parents:
            if getattr(part.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError('Katalog nie może być dowiązaniem.')
        yield str(path), None
        return
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor or '.', flags)
    try:
        for part in path.parts[bool(path.anchor):-1]:
            nxt = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = nxt
        yield path.name, fd
    finally:
        os.close(fd)


def _read(path: Path, limit: int) -> bytes:
    with _parent(path) as (leaf, directory):
        before = os.stat(leaf, dir_fd=directory, follow_symlinks=False)
        if (not stat.S_ISREG(before.st_mode)
                or getattr(before, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError('Wybierz zwykły plik, bez dowiązań.')
        if before.st_size > limit:
            raise ValueError('Plik przekracza limit rozmiaru.')
        flags = (os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
                 | getattr(os, 'O_BINARY', 0))
        with os.fdopen(os.open(leaf, flags, dir_fd=directory), 'rb') as stream:
            if not os.path.samestat(before, os.fstat(stream.fileno())):
                raise ValueError('Plik zmienił się podczas otwierania.')
            data = stream.read(limit + 1)
            if len(data) > limit:
                raise ValueError('Plik przekracza limit rozmiaru.')
            return data


def make_package(source: str, name: str | None = None) -> dict:
    """Local CLI helper, never accept a remote client's filename as source."""
    source = os.fspath(source)
    if '://' in source:
        default, kind, body = _url(source), 'url', source
    else:
        path = Path(source)
        kind = KINDS.get(path.suffix.lower())
        if not kind:
            raise ValueError('Wybierz HTML, Markdown, TXT, CSV albo adres HTTPS. '
                             'Dla programu natywnego użyj instalatora właściwego dla systemu docelowego.')
        default = path.stem
        try:
            body = _read(path, MAX_CONTENT).decode('utf-8-sig')
        except UnicodeDecodeError as exc:
            raise ValueError('Zapisz plik w kodowaniu UTF-8.') from exc
    return _validate(dict(schema=SCHEMA, name=default if name is None else name,
                          kind=kind, content=body, sha256=hashlib.sha256(body.encode()).hexdigest()))


def _write(path: Path, data: bytes) -> None:
    if not path.name.lower().endswith(SUFFIX):
        raise ValueError('Nazwa wyjściowa powinna kończyć się na .pageapp.json')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    with _parent(path) as (leaf, directory):
        with os.fdopen(os.open(leaf, flags, 0o600, dir_fd=directory), 'wb') as stream:
            stream.write(data)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Przenośne aplikacje i dokumenty PageVM.')
    sub = parser.add_subparsers(dest='command', required=True)
    pack = sub.add_parser('pack', help='Spakuj jeden plik UTF-8 lub skrót HTTPS.')
    pack.add_argument('source', metavar='PLIK_LUB_HTTPS')
    pack.add_argument('--name', metavar='NAZWA')
    pack.add_argument('-o', '--output', type=Path, metavar='PLIK.pageapp.json')
    sub.add_parser('inspect', help='Sprawdź paczkę bez uruchamiania.').add_argument('path', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'pack':
            obj = make_package(args.source, args.name)
            stem = _url(obj['content']) if obj['kind'] == 'url' else Path(args.source).stem
            target = args.output or Path(stem + SUFFIX)
            _write(target, encode_package(obj))
            print(target)
        else:
            obj = read_package(_read(args.path, MAX_PACKAGE))
            obj['bytes'] = len(obj.pop('content').encode())
            print(json.dumps(obj, ensure_ascii=False))
        return 0
    except FileExistsError:
        print('Plik już istnieje. Wybierz inną ścieżkę przez -o.', file=sys.stderr)
    except (ValueError, OSError) as exc:
        print('Błąd.', exc, file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
