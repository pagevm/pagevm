"""PageVM -> safe local report -> optional native LibreOffice, using a fresh profile."""
import os, shutil, tempfile, subprocess, re
from pathlib import Path
from xml.sax.saxutils import escape
import portable

def money(n):
    return f'{n//100},{n%100:02d} zł'

def document(data):
    rows=data['rows']
    if not isinstance(rows,list) or not 1<=len(rows)<=2000:raise ValueError('Nieprawidłowa liczba wierszy')
    total=0; body=[]
    for i,item in enumerate(rows,1):
        if not isinstance(item,list) or len(item)!=2:raise ValueError('Nieprawidłowy wiersz')
        name,amount=item
        if not isinstance(name,str) or not 1<=len(name)<=100 or re.search(r'[\x00-\x1f\ud800-\udfff\ufffe\uffff]',name):
            raise ValueError('Nieprawidłowa etykieta')
        if type(amount)!=int or not 0<=amount<10**10:raise ValueError('Nieprawidłowa kwota')
        total+=amount
        body.append(f'<text:p>{i}. {escape(name)} — {money(amount)}</text:p>')
    if data['amountCents']!=total:raise ValueError('Niespójna suma')
    amounts=''.join(body)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"
 xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"
 office:mimetype="application/vnd.oasis.opendocument.text" office:version="1.3">
 <office:styles>
 <style:style style:name="Brand" style:family="paragraph">
 <style:paragraph-properties fo:margin-bottom="0.35cm"/>
 <style:text-properties fo:color="#5140cb" fo:font-size="13pt" fo:font-weight="bold"/></style:style>
 <style:style style:name="Title" style:family="paragraph">
 <style:paragraph-properties fo:margin-bottom="0.5cm"/>
 <style:text-properties fo:color="#192642" fo:font-size="22pt" fo:font-weight="bold"/></style:style>
 </office:styles>
 <office:body><office:text>
 <text:p text:style-name="Brand">PageVM  /  Raport z wydatków</text:p>
 <text:p text:style-name="Title">Suma wydatków • {money(total)}</text:p>
 <text:p text:style-name="Brand">Liczba pozycji • {len(rows)}</text:p>
 {amounts}</office:text></office:body>
</office:document>'''.encode()

def save(path,data):
    fmt=path.suffix.lower().lstrip('.')
    if fmt not in ('fodt','odt','pdf'):raise ValueError('Wybierz .fodt, .odt lub .pdf')
    if path.exists():raise ValueError('Wybierz nową nazwę raportu.')
    body=document(data)
    if fmt!='fodt':
        executable=shutil.which('soffice') or shutil.which('libreoffice')
        if not executable:raise ValueError('Brak lokalnego LibreOffice w PATH. Zapisz plik .fodt.')
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d).resolve()
            src=folder/'report.fodt'
            src.write_bytes(body)
            try:
                subprocess.run([executable,'-env:UserInstallation='+(folder/'profile').as_uri(),
                '--headless','--norestore','--convert-to',fmt,'--outdir',str(folder),str(src)],
                check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,timeout=50,cwd=folder)
            except subprocess.SubprocessError as e:
                raise ValueError('LibreOffice nie ukończył eksportu.') from e
            body=src.with_suffix('.'+fmt).read_bytes()
            if not body.startswith(b'%PDF-' if fmt=='pdf' else b'PK\x03\x04'):raise ValueError('Błąd eksportu')
    flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0)
    with portable._parent(path) as (leaf,directory):
        with os.fdopen(os.open(leaf,flags,0o600,dir_fd=directory),'wb') as f:f.write(body)
    print(f'{path} • {len(body)} B • {money(data["amountCents"])}')

