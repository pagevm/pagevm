"""Build a self-contained offline workbench. No network, no automatic HTML execution."""
import argparse, base64, json, os, hashlib
from pathlib import Path
import portable, server

def input_package(source):
    if source.lower().endswith(portable.SUFFIX) and not source.lower().startswith('https://'):
        return portable.read_package(portable._read(Path(source),portable.MAX_PACKAGE))
    return portable.make_package(source)

def compose(sources):
    if not 1<=len(sources)<=16:
        raise ValueError('Wybierz 1–16 pojedynczych plików lub skrótów HTTPS.')
    items=[]; total=0; seen=set()
    for source in sources:
        pkg=input_package(source)
        if pkg['sha256'] in seen:raise ValueError('Wybrano więcej niż raz tę samą treść.')
        seen.add(pkg['sha256'])
        total+=len(portable.encode_package(pkg))
        if total>2*1024*1024:raise ValueError('Razem pakiety muszą się zmieścić w 2 MiB.')
        items.append(pkg)
    data=json.dumps(items,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    return server.page(bridge=False,seed={'id':hashlib.sha256(data).hexdigest(),
      'body':base64.b64encode(data).decode('ascii')})

def main(args):
    p=argparse.ArgumentParser(description='Utwórz jeden HTML z PageVM i wybranymi plikami. Dane będą jawne.')
    p.add_argument('sources',nargs='+',metavar='PLIK')
    p.add_argument('-o','--output',required=True,type=Path,metavar='PRACOWNIA.html')
    a=p.parse_args(args)
    if a.output.suffix.lower()!='.html':raise ValueError('Plik docelowy musi mieć rozszerzenie .html.')
    body=compose(a.sources)
    flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0)
    with portable._parent(a.output) as (leaf,directory):
        with os.fdopen(os.open(leaf,flags,0o600,dir_fd=directory),'wb') as f:f.write(body)
    print(f'{a.output} • {len(body)} B • {len(a.sources)} elementów. Plik zawiera jawne dane.')

