"""Private LibreOffice UNO pipe. The child uses the system Python paired with pyuno."""
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile
import time

OUTPUTS = ('ledger.ods', 'report.odt', 'report.pdf')


def _validate(rows, expected):
    if type(expected) is not int or not isinstance(rows, (list, tuple)) or not 1 <= len(rows) <= 2000:
        raise ValueError('Nieprawidłowa liczba pozycji lub suma.')
    for item in rows:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValueError('Wiersz potrzebuje nazwy i kwoty w groszach.')
        label, cents = item
        if not isinstance(label, str) or not 1 <= len(label) <= 100 or not label.strip() or not label.isprintable():
            raise ValueError('Nieprawidłowa nazwa pozycji.')
        if type(cents) is not int or not 0 <= cents < 10**10:
            raise ValueError('Nieprawidłowa kwota w groszach.')
    if sum(amount for _, amount in rows) != expected:
        raise ValueError('Odrzucono niezgodną sumę wejściową.')


def _worker(dest, rows, expected, limit):
    _validate(rows, expected)
    visible = os.environ.get('PAGEVM_UNO_VISIBLE') == '1'
    mode = [] if visible else ['--headless']
    env = dict(os.environ, SAL_USE_VCLPLUGIN='gen' if visible else 'svp',
               SAL_DISABLE_OPENCL='1', SAL_DISABLESKIA='1', LANG='C.UTF-8')
    if visible:
        env['DISPLAY'] = os.environ.get('PAGEVM_UNO_DISPLAY', ':98')
    pipe = 'pipe,name=pvm_' + secrets.token_hex(18) + ';urp;'
    name = os.environ.get('PAGEVM_SOFFICE', '/usr/lib/libreoffice/program/soffice')
    inprocess = os.environ.get('PAGEVM_UNO_LOCAL') == '1'
    if visible and inprocess:
        raise ValueError('LibreOfficeKit działa bez ekranu.')
    if inprocess:
        # Some runtimes lack Unix sockets. Initialize VCL with LibreOfficeKit
        # inside this short-lived child before loading the local UNO context.
        import ctypes
        base = Path(name).resolve().parent
        profile = dest / 'profile'
        profile.mkdir(mode=0o700)
        os.environ.update(env, UserInstallation=profile.as_uri())
        libpath = base/'libsofficeapp.so'
        if not libpath.exists():
            libpath = base/'libmergedlo.so'
        lib = ctypes.CDLL(str(libpath), mode=ctypes.RTLD_GLOBAL)
        hook = lib.libreofficekit_hook_2
        hook.restype = ctypes.c_void_p
        hook.argtypes = (ctypes.c_char_p, ctypes.c_char_p)
        kit = hook(bytes(base), profile.as_uri().encode())
        if not kit:
            raise RuntimeError('Brak kontekstu LibreOfficeKit.')
    import uno
    def prop(key, value):
        p = uno.createUnoStruct('com.sun.star.beans.PropertyValue')
        p.Name, p.Value = key, value
        return p
    def money(amount):
        return f'{amount // 100},{amount % 100:02d} zł'
    with tempfile.TemporaryDirectory(prefix='pvm-uno-') as tmp:
        args = [name, '-env:UserInstallation='+Path(tmp).resolve().as_uri(),
                '--accept='+pipe+'StarOffice.ServiceManager', '--norestore',
                '--nodefault', '--nofirststartwizard', '--nologo', *mode]
        process = None if inprocess else subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        desktop = None
        docs = []
        try:
            local = uno.getComponentContext()
            if inprocess:
                remote = local
            else:
                resolver = local.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver', local)
                deadline = time.monotonic() + limit * .83
                while True:
                    if process.poll() is not None:
                        raise RuntimeError('LibreOffice zakończył pracę przed ustanowieniem połączenia UNO.')
                    try:
                        remote = resolver.resolve('uno:'+pipe+'StarOffice.ComponentContext')
                        break
                    except Exception:
                        if time.monotonic() >= deadline:
                            raise TimeoutError('Brak odpowiedzi UNO.') from None
                        time.sleep(.15)
            desktop = remote.ServiceManager.createInstanceWithContext('com.sun.star.frame.Desktop', remote)
            def open_doc(uri, read=False):
                options = (prop('Hidden', read or not visible), prop('ReadOnly', read),
                           prop('MacroExecutionMode', uno.getConstantByName('com.sun.star.document.MacroExecMode.NEVER_EXECUTE')),
                           prop('UpdateDocMode', uno.getConstantByName('com.sun.star.document.UpdateDocMode.NO_UPDATE')))
                doc = desktop.loadComponentFromURL(uri, '_blank', 0, options)
                if doc is None:
                    raise RuntimeError('Nie można otworzyć dokumentu UNO.')
                docs.append(doc)
                return doc
            def close_doc():
                docs.pop().close(True)
            def save(doc, filename, kind):
                target = (dest / filename).as_uri()
                options = (prop('FilterName', kind), prop('Overwrite', False))
                if kind == 'writer_pdf_Export':
                    doc.storeToURL(target, options)
                else:
                    doc.storeAsURL(target, options)
                return target

            calc = open_doc('private:factory/scalc')
            sheet = calc.getSheets().getByIndex(0)
            sheet.getCellRangeByName('A1:B1').setDataArray((('Pozycja', 'Kwota PLN'),))
            # Input labels are strings, never interpreted as formula expressions.
            sheet.getCellRangeByPosition(0, 1, 1, len(rows)).setDataArray(
                tuple((label, amount/100) for label, amount in rows))
            sheet.getCellByPosition(0, len(rows)+1).String = 'Razem'
            cell = sheet.getCellByPosition(1, len(rows)+1)
            formula = '=SUM(B2:B'+str(len(rows)+1)+')'
            cell.Formula = formula
            sheet.getColumns().getByIndex(0).Width = 7200
            sheet.getColumns().getByIndex(1).Width = 4200
            calc.calculateAll()
            if cell.Error or round(cell.Value*100) != expected:
                raise RuntimeError('Wynik formuły Calc jest niezgodny.')
            ods = save(calc, 'ledger.ods', 'calc8')
            close_doc()
            check = open_doc(ods, True)
            saved = check.getSheets().getByIndex(0).getCellByPosition(1, len(rows)+1)
            check.calculateAll()
            total = round(saved.Value*100)
            if saved.Error or not saved.Formula.startswith('=SUM(') or total != expected:
                raise RuntimeError('Nie potwierdzono sumy w zapisanym ODS.')
            close_doc()
            writer = open_doc('private:factory/swriter')
            content = ['PageVM   /   Zestawienie wydatków', 'Razem  '+money(total), '']
            content.extend(f'{i}. {label}  —  {money(v)}' for i,(label,v) in enumerate(rows,1))
            writer.Text.String = '\r'.join(content)
            head = writer.Text.createTextCursor()
            head.gotoStart(False)
            head.gotoEndOfParagraph(True)
            head.CharHeight = 18.0
            head.CharColor = 0x5140CB
            odt = save(writer, 'report.odt', 'writer8')
            save(writer, 'report.pdf', 'writer_pdf_Export')
            close_doc()
            read = open_doc(odt, True)
            if read.Text.String.splitlines() != content:
                raise RuntimeError('Niezgodna zawartość zapisanego ODT.')
            close_doc()
            with (dest/'report.pdf').open('rb') as f:
                if f.read(5) != b'%PDF-':
                    raise RuntimeError('Brak nagłówka PDF.')
            return {'ok':True, 'engine':'LibreOffice UNO', 'amountCents':total,
                    'formula':formula, 'calcReadBack':True, 'writerReadBack':True,
                    'pdfHeader':True, 'visibleRequested':visible, 'rows':len(rows),
                    'transport':'LibreOfficeKit' if inprocess else 'pipe',
                    'files':list(OUTPUTS)}
        finally:
            while docs:
                try:
                    docs.pop().dispose()
                except Exception:
                    pass
            if desktop is not None and not inprocess:
                try:
                    desktop.terminate()
                except Exception:
                    pass
            if process is not None:
                try:
                    process.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


def produce(out: Path, rows: list[list[str, int]], expected: int) -> dict:
    """Create and verify new files. No user-provided documents or macros are opened."""
    _validate(rows, expected)
    out = Path(out)
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if out.is_symlink() or any(os.path.lexists(out/n) for n in OUTPUTS):
        raise FileExistsError('Oczekiwano nowego katalogu dla dokumentów UNO.')
    timeout = int(os.environ.get('PAGEVM_UNO_TIMEOUT', '90'))
    if not 5 <= timeout <= 600:
        raise ValueError('Limit czasu UNO powinien wynosić od 5 do 600 s.')
    py = os.environ.get('PAGEVM_UNO_PYTHON','/usr/bin/python3')
    env = {k:os.environ[k] for k in ('LANG','LC_ALL','PATH','HOME','TMPDIR','DISPLAY','XAUTHORITY',
           'PAGEVM_SOFFICE','PAGEVM_UNO_LOCAL','PAGEVM_UNO_DISPLAY','PAGEVM_UNO_VISIBLE') if k in os.environ}
    if 'PAGEVM_UNO_OVERLAY' in os.environ:
        overlay = os.environ['PAGEVM_UNO_OVERLAY']
        env.update(PYTHONPATH=overlay, LD_LIBRARY_PATH=overlay+':/usr/lib/libreoffice/program')
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='.pvm-uno-',dir=out) as stage:
        cmd = [py, '-B', str(Path(__file__).resolve()), '--private-worker', str(Path(stage).resolve()), str(timeout)]
        worker = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=env, start_new_session=True)
        try:
            raw, error = worker.communicate(json.dumps([rows,expected]).encode(),timeout=timeout)
        except subprocess.TimeoutExpired:
            try:os.killpg(worker.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            worker.wait()
            raise TimeoutError('Przekroczono czas pracy LibreOffice UNO.') from None
        if worker.returncode:
            if b"import uno" in error or b"No module named 'uno'" in error:
                raise RuntimeError('Brak python3-uno. Sprawdź systemowy Python i wersję LibreOffice.')
            if b"FileNotFoundError" in error:
                raise RuntimeError('Brak programu LibreOffice. Sprawdź PAGEVM_SOFFICE.')
            # Restrict diagnostics to error classes and messages from this adapter.
            last = error.decode('utf-8','replace').strip().splitlines()[-1:] or ['worker']
            brief = last[0] if last[0].startswith(('RuntimeError: ', 'TimeoutError: ')) else last[0].split(':')[0]
            raise RuntimeError('Błąd UNO • '+brief[:120])
        result = json.loads(raw.decode().strip().splitlines()[-1])
        if not result.get('ok') or result['amountCents'] != expected:
            raise RuntimeError('Brak potwierdzenia UNO.')
        made = []
        try:
            for n in OUTPUTS:
                src = Path(stage)/n
                src.chmod(0o600)
                os.link(src,out/n)
                made.append(out/n)
        except OSError:
            for f in made:
                f.unlink(missing_ok=True)
            raise
        result['elapsedMs'] = round((time.monotonic()-start)*1000,1)
        return result


if __name__ == '__main__' and sys.argv[1:2] == ['--private-worker']:
    data, target = json.load(sys.stdin)
    try:
        answer = _worker(Path(sys.argv[2]), data, target, int(sys.argv[3]))
        print(json.dumps(answer), flush=True)
    except Exception:
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    # No Python finalizers may outlive the private VCL runtime.
    os._exit(0)
