"""Optional acceptance test. Requires Playwright, Chromium, LibreOffice and pdftotext."""
from verify_ui import ROOT,bridge
from playwright.sync_api import sync_playwright
from pathlib import Path
import tempfile, subprocess, zipfile, shutil, os, json
from xml.etree import ElementTree as ET

def run():
    native=shutil.which('soffice') or shutil.which('libreoffice')
    assert native and shutil.which('pdftotext')
    record={'version':subprocess.check_output([native,'--version'],text=True,timeout=40).strip()}
    with sync_playwright() as pw,bridge() as (url,command),tempfile.TemporaryDirectory() as td:
        b=pw.chromium.launch(executable_path=os.getenv('PAGEVM_CHROMIUM') or None,args=['--disable-dev-shm-usage'])
        p=b.new_page()
        p.goto(url)
        p.wait_for_function('document.querySelector("#mode").textContent==="CLI połączone"')
        p.set_input_files('#file',ROOT/'light/examples/projekt.csv')
        p.click('#usecsv')
        p.click('#demo')
        p.fill('#editor','prywatny-tekst')
        files={}
        for fmt in ['fodt','odt','pdf']:
            dest=Path(td)/('wycena.'+fmt)
            command('report',str(dest))
            if fmt=='pdf':content=subprocess.check_output(['pdftotext',str(dest),'-'],text=True)
            else:
                xml=dest.read_bytes() if fmt=='fodt' else zipfile.ZipFile(dest).read('content.xml')
                content=''.join(ET.fromstring(xml).itertext())
            assert all(x in content for x in ['450,00','160,20','230,40','59,40']),fmt
            assert 'prywatny-tekst' not in content
            files[fmt]={'bytes':dest.stat().st_size,'total_450':True,'all_three_rows':True,'personal_note_excluded':True}
        b.close()
    record.update(ok=True,files=files)
    print(record)
    Path(__file__).with_suffix('.json').write_text(json.dumps(record,indent=2,ensure_ascii=False)+'\n')

if __name__=='__main__':run()
