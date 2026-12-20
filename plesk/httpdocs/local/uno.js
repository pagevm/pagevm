'use strict';
// Runs on the office thread after the pinned ZetaJS bridge has initialized.
Module.zetajs.then(z => {
  const office = z.uno.com.sun.star;
  const desktop = office.frame.Desktop.create(z.getUnoComponentContext());
  const port = z.mainPort;
  const property = (Name, Value) => new office.beans.PropertyValue({Name, Value});
  const never = () => new z.Any(z.type.short, 0);
  const filters = {
    writer: {odt:'writer8', docx:'Office Open XML Text', pdf:'writer_pdf_Export'},
    calc: {ods:'calc8', xlsx:'Calc MS Excel 2007 XML', pdf:'calc_pdf_Export'}
  };
  let doc;
  function classify(model) {
    if (model?.supportsService('com.sun.star.sheet.SpreadsheetDocument')) return 'calc';
    if (model?.supportsService('com.sun.star.text.TextDocument')) return 'writer';
    throw Error('Ten typ dokumentu nie jest obsługiwany.');
  }

  // A job never writes to the editor's visible document, even on failure.
  function report({kind, rows, totalCents, format}) {
    if (!Object.hasOwn(filters, kind) || !Object.hasOwn(filters[kind], format))
      throw Error('Niezgodny typ dokumentu.');
    if (!Array.isArray(rows) || !rows.length || rows.length > 2000 ||
        !rows.every(row => Array.isArray(row) && row.length === 2 &&
          typeof row[0] === 'string' && row[0].length <= 100 && row[0].trim() === row[0] &&
          row[0] && !/^[=+@-]|[\p{C}\p{Zl}\p{Zp}]/u.test(row[0]) &&
          Number.isSafeInteger(row[1]) && row[1] >= 0 && row[1] < 1e10) ||
        rows.reduce((v,r) => v+r[1], 0) !== totalCents)
      throw Error('Błędne pozycje lub niezgodna suma wejściowa.');
    const sheet = kind === 'calc';
    const cellFormula = '=SUM(B2:B'+(rows.length+1)+')';
    const price = n => Math.floor(n/100)+','+String(n%100).padStart(2,'0')+' zł';
    const text = ['PageVM / Zestawienie wydatków','Razem '+price(totalCents),'',
      ...rows.map(([name,n],i) => (i+1)+'. '+name+' — '+price(n))].join('\n');
    const path = ext => 'file:///tmp/pagevm/job.' + ext;
    const verifiedAs = format === 'pdf' ? (sheet ? 'ods' : 'odt') : format;
    function temporary(url) {
      const model = desktop.loadComponentFromURL(url, '_blank', 0, [
        property('Hidden', true), property('Silent', true), property('AsTemplate', true),
        property('MacroExecutionMode', never()), property('UpdateDocMode', never())
      ]);
      if (!model) throw Error('Nie można utworzyć dokumentu roboczego.');
      return model;
    }
    function release(model) {
      try { model.setModified(false); model.close(true); }
      catch { model.dispose(); }
    }
    function access(model) {
      const first = model.getSheets().getByIndex(0);
      return (x,y) => first.getCellByPosition(x,y);
    }
    function fill(model) {
      if (!sheet) {
        model.getText().setString(text);
        return;
      }
      const cell = access(model);
      cell(0,0).setString('Pozycja');
      cell(1,0).setString('Kwota PLN');
      rows.forEach(([name,n],i) => {
        cell(0,i+1).setString(name);
        cell(1,i+1).setValue(n/100);
      });
      cell(0,rows.length+1).setString('Razem');
      cell(1,rows.length+1).setFormula(cellFormula);
      model.calculateAll();
    }
    function verify(model) {
      if (classify(model) !== kind) throw Error('Ponowne otwarcie zwróciło inny typ dokumentu.');
      if (!sheet) {
        const value = model.getText().getString().replace(/\r\n?/g, '\n');
        if (value !== text) throw Error('Tekst odczytany przez Writer różni się od danych.');
        return totalCents;
      }
      model.calculateAll();
      const cell = access(model);
      const sum = cell(1,rows.length+1);
      const cents = Math.round(sum.getValue()*100);
      if (sum.getError() || sum.getFormula() !== cellFormula || cents !== totalCents ||
          rows.some(([name,n],i) => cell(0,i+1).getString() !== name ||
               Math.round(cell(1,i+1).getValue()*100) !== n))
        throw Error('Formuła, pozycje lub wynik odczytany przez Calc nie zgadzają się.');
      return cents;
    }
    const model = temporary(sheet ? 'private:factory/scalc' : 'private:factory/swriter');
    try {
      fill(model);
      verify(model);
      for (const ext of new Set([verifiedAs, format])) {
        model.storeToURL(path(ext), [
          property('FilterName', filters[kind][ext]), property('Overwrite', true)
        ]);
      }
    } finally { release(model); }
    const copy = temporary(path(verifiedAs));
    try {
      return {ok:true, kind, format, verifiedAs, readBack:true, rows:rows.length,
        formula:sheet ? cellFormula : null, amountCents:verify(copy)};
    } finally { release(copy); }
  }

  port.onmessage = ({data}) => {
    try {
      if (data.cmd === 'report') {
        port.postMessage({cmd:'report', result:report(data)});
      } else if (data.cmd === 'open' || data.cmd === 'new') {
        const input = data.cmd === 'open';
        if (input && !/^(ods|odt|docx|xlsx)$/.test(data.ext)) throw Error('Nieobsługiwane rozszerzenie.');
        const url = input ? 'file:///tmp/pagevm/in.' + data.ext :
          (data.kind === 'calc' ? 'private:factory/scalc' : 'private:factory/swriter');
        const next = desktop.loadComponentFromURL(url, '_blank', 0, [
          property('MacroExecutionMode', never()), property('UpdateDocMode', never()),
          property('AsTemplate', input), property('Silent', true)
        ]);
        if (!next) throw Error('Nie można otworzyć pliku. Sprawdź jego format i zabezpieczenia.');
        let kind;
        try {
          kind = classify(next);
          next.getCurrentController().getFrame().getContainerWindow().FullScreen = true;
        } catch (e) {
          next.close(true);
          throw e;
        }
        const previous = doc;
        doc = next;
        if (previous) {
          try { previous.setModified(false); previous.close(true); } catch { /* Closed inside the GUI. */ }
        }
        port.postMessage({cmd:'ready', kind, formats:Object.keys(filters[kind])});
      } else if (data.cmd === 'save') {
        const current = desktop.getCurrentComponent() || doc;
        const names = filters[classify(current)];
        if (!Object.hasOwn(names, data.ext)) throw Error('Wybierz format właściwy dla aktywnego dokumentu.');
        current.storeToURL('file:///tmp/pagevm/out.' + data.ext, [
          property('FilterName', names[data.ext]), property('Overwrite', true)
        ]);
        port.postMessage({cmd:'saved', ext:data.ext});
      }
    } catch (e) {
      port.postMessage({cmd:'error', message:e.message || e.Message || 'Błąd odczytu lub zapisu dokumentu.'});
    }
  };
  port.postMessage({cmd:'booted'});
});
