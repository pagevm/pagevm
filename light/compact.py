#!/usr/bin/env python3
"""PageVM ZIP <-> content-addressed store. Never run or extract archive members."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import unicodedata
import zipfile
import zlib

SCHEMA = 'pagevm.store/1'
INDEX = 'index.json'
COUNT = 8192
MAX_MEMBER = 256 << 20
MAX_TOTAL = 1536 << 20
MAX_ARCHIVE = 2 << 30
MAX_INDEX = 4 << 20
BLOCK = 256 << 10
RESERVED = re.compile(r'(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])', re.I)


def require(ok, msg='Nieprawidłowy format danych'):
    if not ok:
        raise ValueError(msg)


def preflight(f):
    """Bound allocation by ZipFile before it allocates the central directory."""
    size = f.seek(0, 2)
    require(22 <= size <= MAX_ARCHIVE, 'Rozmiar ZIP poza zakresem')
    f.seek(max(0, size - 65557))
    tail = f.read()
    end = tail.rfind(b'PK\x05\x06')
    require(end >= 0 and end + 22 <= len(tail))
    disk, cd_disk, count, n, length, start, comment = struct.unpack_from('<4H2IH',tail,end+4)
    require(disk == cd_disk == 0 and 1 <= count == n <= COUNT+1)
    require(length <= MAX_INDEX and end+22+comment == len(tail) and
            start+length+22+comment == size, 'Wymagany jednoczęściowy ZIP bez ZIP64')
    f.seek(start)
    cd = f.read(length)
    pos = 0
    for _ in range(count):
        require(pos + 46 <= length and cd[pos:pos+4] == b'PK\x01\x02')
        pos += 46 + sum(struct.unpack_from('<3H', cd, pos+28))
    require(pos == length)
    f.seek(0)


def valid_name(name):
    require(type(name) is str and 0 < len(name.encode('utf-8')) <= 1024)
    require(not any(c in '<>:"\\|?*' or ord(c) < 32 or ord(c) == 127 for c in name),
            'Niedozwolony znak w nazwie')
    parts = name.removesuffix('/').split('/')
    for piece in parts:
        require(piece and len(piece.encode('utf-8')) <= 255 and not piece.endswith((' ', '.'))
                and not RESERVED.fullmatch(piece.split('.')[0].rstrip(' ')),
                'Niedozwolona ścieżka ZIP')
    return unicodedata.normalize('NFC',name.removesuffix('/')).casefold()


def validate(rows, store=False):
    require(type(rows) is list and 1 <= len(rows) <= COUNT+int(store))
    seen = {}
    total = 0
    for r in rows:
        require(type(r) is dict and set(r) == {'name','mode','size','sha256','date','compression'})
        name = r['name']
        key = valid_name(name)
        require(key not in seen,'Powtórzona ścieżka ZIP')
        directory = name.endswith('/')
        seen[key] = directory
        require(type(r['mode']) is int and 0 <= r['mode'] <= 0o777)
        require(type(r['size']) is int and 0 <= r['size'] <= MAX_MEMBER)
        require(not directory or r['size'] == 0)
        require(type(r['sha256']) is str and re.fullmatch('[a-f0-9]{64}',r['sha256']))
        require(type(r['compression']) is int and r['compression'] in (0,8))
        date = r['date']
        require(type(date) is list and len(date)==6 and all(type(v) is int for v in date))
        require(1980 <= date[0] <= 2107 and date[5] % 2 == 0)
        datetime.datetime(*date)
        total += r['size']
        require(total <= MAX_TOTAL + (MAX_INDEX if store else 0), 'Przekroczony limit danych')
    for key in seen:
        p = key
        while '/' in p:
            p = p.rsplit('/',1)[0]
            require(seen.get(p,True),'Konflikt pliku z katalogiem')


def stream(z, item, sink=None):
    """CRC via ZipExtFile and SHA-256 over uncompressed bytes, bounded copies."""
    h = hashlib.sha256()
    n = 0
    with z.open(item) as src:
        while True:
            data = src.read(BLOCK)
            if not data:
                break
            n += len(data)
            require(n <= item.file_size <= MAX_MEMBER)
            h.update(data)
            if sink is not None:
                sink.write(data)
    require(n == item.file_size)
    return h.hexdigest()


def inspect_archive(z, store=False):
    rows = []
    for i in z.infolist():
        require(i.filename == i.orig_filename and not i.flag_bits & ~0x80e,
                'Niedozwolony nagłówek ZIP')
        mode = i.external_attr >> 16
        expected = stat.S_IFDIR if i.is_dir() else stat.S_IFREG
        require(stat.S_IFMT(mode) in (0,expected) and not mode & 0o7000,
                'Niedozwolony typ pliku lub tryb Unix')
        perms = mode & 0o777 if mode else (0o755 if i.is_dir() else 0o644)
        rows.append(dict(name=i.filename, mode=perms, date=list(i.date_time),
                         size=i.file_size, compression=i.compress_type, sha256='0'*64))
    validate(rows,store)
    return rows


def inventory(z):
    rows = inspect_archive(z)
    for row,item in zip(rows,z.infolist()):
        row['sha256'] = stream(z,item)
    return rows


def store_rows(z):
    inspect_archive(z,True)
    require(INDEX in z.namelist() and z.getinfo(INDEX).file_size <= MAX_INDEX)
    doc = json.loads(z.read(INDEX).decode('utf-8'))
    require(type(doc) is dict and set(doc) == {'schema','entries'} and doc['schema']==SCHEMA)
    rows = doc['entries']
    validate(rows)
    expected = {INDEX}
    for r in rows:
        blob = 'blobs/'+r['sha256']
        expected.add(blob)
        require(blob in z.NameToInfo and z.getinfo(blob).file_size == r['size'],
                'Brak obiektu lub niezgodny rozmiar')
    require(set(z.namelist()) == expected, 'Nadmiarowe obiekty w magazynie')
    return rows


def write_one(z, item, out, r, as_blob):
    name = 'blobs/'+r['sha256'] if as_blob else r['name']
    info = zipfile.ZipInfo(name, tuple(r['date']))
    info.create_system = 3
    kind = stat.S_IFDIR if name.endswith('/') else stat.S_IFREG
    info.external_attr = (kind | (0o600 if as_blob else r['mode'])) << 16
    if kind == stat.S_IFDIR:
        info.external_attr |= 16
    info.file_size = r['size']
    info.compress_type = r['compression']
    with out.open(info,'w') as dst:
        require(stream(z,item,dst) == r['sha256'],'Niezgodna suma SHA-256 danych')


def pack(z, out):
    rows = inventory(z)
    raw = json.dumps({'schema':SCHEMA,'entries':rows}, ensure_ascii=False,
                     separators=(',',':')).encode('utf-8')
    require(len(raw) <= MAX_INDEX)
    out.writestr(INDEX,raw,compress_type=zipfile.ZIP_DEFLATED)
    written = set()
    for r,item in zip(rows,z.infolist()):
        if r['sha256'] not in written:
            write_one(z,item,out,r,True)
            written.add(r['sha256'])
    return rows


def restore(z, out):
    rows = store_rows(z)
    for r in rows:
        write_one(z,z.getinfo('blobs/'+r['sha256']),out,r,False)
    return rows


def transform(action, source, target):
    require(action in ('compact','restore'))
    source,target = Path(source),Path(target)
    require(stat.S_ISREG(source.lstat().st_mode),'Wejście musi być zwykłym plikiem')
    if os.path.lexists(target):
        raise FileExistsError('Plik docelowy już istnieje')
    size = source.stat().st_size
    with tempfile.TemporaryDirectory(prefix='.pvmstore-',dir=target.parent) as tmp:
        output = Path(tmp)/'new.zip'
        with source.open('rb') as f:
            preflight(f)
            with zipfile.ZipFile(f) as z, zipfile.ZipFile(output,'x',allowZip64=False) as out:
                rows = (pack if action=='compact' else restore)(z,out)
        with output.open('rb') as f:
            preflight(f)
            with zipfile.ZipFile(f) as check:
                if action == 'compact':
                    require(store_rows(check)==rows)
                    for item in check.infolist():
                        if item.filename != INDEX:
                            require(item.filename=='blobs/'+stream(check,item))
                else:
                    require(inventory(check)==rows, 'Niezgodna zawartość odtworzonego archiwum')
        length = output.stat().st_size
        output.chmod(0o600)
        os.link(output,target)
    return dict(action=action,input_bytes=size,output_bytes=length,entries=len(rows),
                unique_payloads=len({r['sha256'] for r in rows}),verified=True)


def main(argv=None):
    parser=argparse.ArgumentParser(description='Deduplikacja ZIP bez rozpakowywania do katalogu')
    parser.add_argument('action',choices=['compact','restore'])
    parser.add_argument('source',type=Path)
    parser.add_argument('target',type=Path)
    args=parser.parse_args(argv)
    try:
        print(json.dumps(transform(args.action,args.source,args.target)))
    except (ValueError,OSError,zipfile.BadZipFile,zipfile.LargeZipFile,RuntimeError,
            OverflowError,EOFError,struct.error,zlib.error) as error:
        parser.exit(1,'Błąd archiwum: '+str(error)+'\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
