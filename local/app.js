'use strict';
// These globals are required by the Emscripten Qt frontend.
const canvas = document.getElementById('qtcanvas');
var Module = {
  canvas,
  uno_scripts:['./zeta.js','./uno.js'],
  locateFile:path => new URL(path, location.href).href,
  printErr:text => {
    const msg = String(text ?? '');
    if (msg.includes('QObject') || msg.includes('QRect(') || msg.includes('unsupported syscall: __syscall_mprotect')) return;
    console.error(msg);
  },
  onAbort:() => Office.fail('Silnik zatrzymał się. Sprawdź wolną pamięć i zgodność przeglądarki.')
};
const Office = (() => {
  const ui = id => document.getElementById(id);
  const base = new URL('./', location.href).href;
  const engine = 'pvm-zeta:' + base + ':9ebd9a487e849a24';
  const params = new URL(location.href).searchParams;
  const kind = params.get('new') === 'calc' ? 'calc' : 'writer';
  const label = {writer:'Writer', calc:'Calc'};
  const mime = {
    pdf:'application/pdf',
    odt:'application/vnd.oasis.opendocument.text',
    ods:'application/vnd.oasis.opendocument.spreadsheet',
    docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  };
  const maxInput = 64 * 1024 * 1024;
  let cache, files, port, warning, watchdog, pending, fileName, changed = false;
  let task;

  function finishJob(error, result) {
    const current = task;
    if (!current) return;
    task = null;
    clearTimeout(current.timer);
    for (const ext of Object.keys(mime)) {
      try { FS.unlink('/tmp/pagevm/job.' + ext); } catch { /* No export of this type. */ }
    }
    busy(false);
    if (error) {
      status(error.message, true);
      current.reject(error);
    } else {
      status('Zweryfikowano ' + result.format.toUpperCase() + ' · dokument w edytorze bez zmian');
      current.resolve(result);
    }
  }

  async function run({kind,rows,totalCents,format}) {
    if (!port || ui('actions').hidden) throw Error('Najpierw uruchom edytor.');
    if (task || ui('save').disabled) throw Error('Edytor jest zajęty.');
    if (!Object.hasOwn(mime, format)) throw Error('Format spoza listy dozwolonych.');
    busy(true);
    status('Tworzę i sprawdzam dokument w tle…');
    return new Promise((resolve,reject) => {
      task = {kind,format,totalCents,count:rows?.length,resolve,reject,start:performance.now()};
      task.timer = setTimeout(() => {
        // A synchronous UNO operation cannot be cancelled while the thread is busy.
        // Reject the caller but keep the lock until we receive the corresponding response.
        reject(Error('Upłynął czas zadania. Poczekaj na zwolnienie edytora przed kolejną próbą.'));
      }, 120000);
      try { port.postMessage({cmd:'report',kind,rows,totalCents,format}); }
      catch (e) { finishJob(e); }
    });
  }
  window.pagevmOffice = Object.freeze({run});

  function status(text, error = false) {
    const target = ui('intro').hidden ? ui('notice') : ui('status');
    target.classList.toggle('error', error);
    target.textContent = text;
  }

  function fail(error) {
    if (task) finishJob(Error('Przerwano pracę silnika UNO.'));
    clearTimeout(watchdog);
    clearTimeout(warning);
    for (const id of ['progress', 'actions', 'intro', 'setup', 'retry'])
      ui(id).hidden = id !== 'intro' && id !== 'retry';
    status(error?.message || String(error), true);
  }

  function busy(value) {
    for (const id of ['open', 'save', 'format']) ui(id).disabled = value;
    if (!value) {
      clearTimeout(warning);
      canvas.focus();
    } else {
      warning = setTimeout(() => status('Sprawdź, czy w edytorze czeka okno dialogowe.', true), 20000);
    }
  }

  async function isolate() {
    if (location.protocol === 'file:' || !window.isSecureContext || !navigator.serviceWorker ||
        !window.caches || !crypto.subtle || !window.WebAssembly) {
      throw Error('Otwórz tę stronę przez HTTPS lub localhost w przeglądarce z obsługą Service Worker. Plik otwarty bezpośrednio z dysku nie obsługuje wymaganej izolacji.');
    }
    if (navigator.storage?.estimate) {
      try {
        const est = await navigator.storage.estimate();
        if (Number.isFinite(est?.quota) && (est.quota - (est.usage || 0)) < 512 * 1024 * 1024) {
          throw Error('Za mało wolnego miejsca w pamięci witryny (< 512 MiB). Zwolnij miejsce na dysku i odśwież stronę.');
        }
      } catch (e) {
        if (e?.message?.includes('Za mało wolnego miejsca')) throw e;
      }
    }
    const sw = navigator.serviceWorker;
    let swFailure = '';
    const onSwMessage = e => {
      const d = e.data;
      if (!d || typeof d !== 'object') return;
      if (d.type === 'pagevm.install-failed' && d.message) {
        swFailure = String(d.message);
      } else if (d.type === 'pagevm.install-progress') {
        const progress = ui('progress');
        progress.hidden = false;
        progress.max = Number(d.total) || 1;
        progress.value = Math.max(0, (Number(d.step) || 1) - 1);
        status('Instaluję ' + d.name + ' (' + d.step + '/' + d.total + ')…');
      }
    };
    sw.addEventListener('message', onSwMessage);
    try {
      let reg;
      try {
        reg = await sw.register('./sw.js', {scope:'./', updateViaCache:'none'});
      } catch (e) {
        reg = await sw.getRegistration(base);
        if (reg?.scope !== base || reg?.active?.scriptURL !== base + 'sw.js') throw e;
      }
      const active = reg.active || reg.installing || reg.waiting;
      if (!active) throw Error('Nie można zainstalować modułu offline.');
      if (active.state !== 'activated') await new Promise((resolve, reject) => {
        active.addEventListener('statechange', () => {
          if (active.state === 'activated') resolve();
          if (active.state === 'redundant') {
            setTimeout(() => reject(Error(swFailure || 'Instalacja offline nie powiodła się. Sprawdź pliki serwera.')), 50);
          }
        });
      });
    } finally {
      sw.removeEventListener('message', onSwMessage);
    }
    if (sw.controller?.scriptURL !== base + 'sw.js' || !window.crossOriginIsolated) {
      if (params.get('coi') === '1') throw Error('Brak izolacji strony. Sprawdź ustawienia COOP, COEP, Service Worker i otwórz stronę w osobnej karcie.');
      params.set('coi', '1');
      location.replace(base + 'index.html?' + params);
      return false;
    }
    if (typeof SharedArrayBuffer !== 'function') throw Error('Przeglądarka nie udostępnia SharedArrayBuffer.');
    if (params.has('coi')) {
      params.delete('coi');
      history.replaceState(null, '', base + 'index.html?' + params);
    }
    return true;
  }

  async function validate(response, file) {
    if (!response?.ok) throw Error('Nie znaleziono składnika ' + file.name + '.');
    // Reading the body as a Blob can spill a large WASM module into a
    // separate disk-backed store before digest and Cache Storage run.
    let bytes;
    try { bytes = await response.arrayBuffer(); }
    catch { throw Error('Błąd odczytu ' + file.name + '. Sprawdź pamięć i połączenie z serwerem, następnie spróbuj ponownie.'); }
    if (bytes.byteLength !== file.bytes) throw Error('Nieprawidłowy rozmiar pliku ' + file.name + '. Sprawdź wersję na serwerze.');
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    const hex = Array.from(digest, v => v.toString(16).padStart(2, '0')).join('');
    if (hex !== file.sha256) throw Error('Suma SHA-256 nie zgadza się dla ' + file.name + '. Uruchomienie zablokowane.');
    return bytes;
  }

  async function ensureEngine(source) {
    ui('setup').hidden = true;
    const progress = ui('progress');
    progress.hidden = false;
    progress.max = files.reduce((total, f) => total + f.bytes, 0);
    progress.value = 0;
    for (const [i, file] of files.entries()) {
      const key = base + file.name;
      const previous = await cache.match(key);
      const step = ' (' + (i + 1) + '/' + files.length + ')';
      if (previous) {
        status('Sprawdzam ' + file.name + step);
        try {
          await validate(previous, file);
        } catch (e) {
          await cache.delete(key);
          throw e;
        }
      } else {
        if (!source) return false;
        status('Pobieram ' + file.name + step);
        const url = source === 'local' ? base + 'vendor/' + file.name : file.url;
        let response;
        try {
          response = await fetch(url, {
            credentials:'omit', referrerPolicy:'no-referrer', redirect:'error', cache:'no-store'
          });
        } catch {
          const hint = source === 'local' ? 'Sprawdź połączenie z serwerem PageVM.' :
            'Sprawdź połączenie i dostęp do CDN. Możesz też przygotować lokalne pliki skryptem local/fetch.py.';
          throw Error('Nie udało się pobrać ' + file.name + '. ' + hint);
        }
        const bytes = await validate(response, file);
        try {
          await cache.put(key, new Response(bytes, {headers:{'Content-Type':file.mime}}));
        } catch {
          throw Error('Nie udało się zachować pliku ' + file.name + '. Zwolnij miejsce i zezwól stronie na przechowywanie danych.');
        }
      }
      progress.value += file.bytes;
    }
    return true;
  }

  function handle({data}) {
    try {
      if (data.cmd === 'report') {
        if (!task) return;
        const r = data.result;
        if (!r.ok || !r.readBack || r.kind !== task.kind || r.format !== task.format ||
            r.amountCents !== task.totalCents || r.rows !== task.count)
          throw Error('Nie można potwierdzić wyniku UNO.');
        const bytes = new Uint8Array(FS.readFile('/tmp/pagevm/job.' + r.format));
        const pdf = r.format === 'pdf';
        const signature = pdf ? '%PDF-' : 'PK\x03\x04';
        if (bytes.length < 100 || !Array.from(signature).every((v,i)=>bytes[i]===v.charCodeAt(0)))
          throw Error('Błędny nagłówek pliku roboczego.');
        finishJob(null,{...r,bytes,mime:mime[r.format],pdfHeader:pdf,ms:performance.now()-task.start});
      } else if (data.cmd === 'booted') {
        FS.mkdir('/tmp/pagevm');
        port.postMessage({cmd:'new',kind});
      } else if (data.cmd === 'ready') {
        clearTimeout(watchdog);
        ui('format').replaceChildren(...data.formats.map(ext => new Option(ext.toUpperCase(), ext)));
        if (pending) {
          fileName = pending.name;
          ui('format').value = pending.ext;
          FS.unlink('/tmp/pagevm/in.' + pending.ext);
          pending = null;
        } else {
          fileName = data.kind === 'writer' ? 'Dokument.odt' : 'Arkusz.ods';
        }
        history.replaceState(null,'',base+'?new='+data.kind);
        document.title = fileName + ' · PageVM ' + label[data.kind];
        ui('name').textContent = fileName;
        ui('actions').hidden = false;
        ui('intro').hidden = true;
        changed = false;
        busy(false);
        status('ZetaOffice ' + label[data.kind] + ' · silnik w pamięci lokalnej');
        document.body.dataset.ready=data.kind;
        window.dispatchEvent(new Event('resize'));
      } else if (data.cmd === 'saved') {
        const path = '/tmp/pagevm/out.' + data.ext;
        const blob = new Blob([FS.readFile(path)], {type:mime[data.ext]});
        FS.unlink(path);
        if (!blob.size) throw Error('Pusta kopia dokumentu.');
        const anchor = document.createElement('a');
        anchor.download = fileName.replace(/\.[^.]+$/, '') + '.' + data.ext;
        anchor.href = URL.createObjectURL(blob);
        anchor.click();
        setTimeout(() => URL.revokeObjectURL(anchor.href), 60000);
        status('Sprawdź pobrane pliki. Kopia ma ' + blob.size.toLocaleString('pl-PL') + ' B.');
        busy(false);
      } else if (data.cmd === 'error') {
        throw Error(data.message);
      }
    } catch (e) {
      if (task) return finishJob(e);
      if (!ui('intro').hidden) return fail(e);
      if (pending) {
        try { FS.unlink('/tmp/pagevm/in.' + pending.ext); } catch { /* No file created. */ }
        pending = null;
      }
      busy(false);
      status(e.message, true);
    }
  }

  async function start(source) {
    if (!await ensureEngine(source)) {
      ui('progress').hidden = true;
      status('Silnik wymaga instalacji.');
      try {
        const flag = await fetch('./vendor/ready.json', {cache:'no-store', credentials:'omit', redirect:'error'});
        if (flag.ok && (await flag.json()).sha256 === files[0].sha256) {
          ui('local').hidden = false;
          status('Wybierz źródło instalacji.');
        }
      } catch { /* A local mirror is optional. */ }
      ui('setup').hidden = false;
      return;
    }
    if (params.get('prepare')==='1') {
      ui('progress').hidden=true;
      ui('prepared').hidden=false;
      status('Składniki sprawdzone. Możesz otworzyć edytor bez dostępu do serwera.');
      document.body.dataset.ready='cache';
      return;
    }
    status('Uruchamiam ZetaOffice ' + label[kind] + '…');
    ui('progress').removeAttribute('value');
    watchdog = setTimeout(() => fail('Upłynął czas uruchamiania. Sprawdź pamięć i obsługę WebAssembly.'), 120000);
    const script = document.createElement('script');
    script.src = './soffice.js';
    script.onerror = () => fail('Nie można wczytać silnika z pamięci przeglądarki.');
    script.onload = () => Module.uno_main.then(channel => {
      port = channel;
      port.onmessage = handle;
    }).catch(fail);
    document.body.appendChild(script);
  }

  async function open(file) {
    if (!file || task || ui('save').disabled) return;
    const ext = file.name.split('.').pop().toLowerCase();
    if (!/\.(docx|xlsx|odt|ods)$/i.test(file.name) || !file.size || file.size > maxInput)
      return status('Wybierz niepusty plik DOCX, ODT, XLSX lub ODS do 64 MiB.', true);
    if (changed && !confirm('Otworzyć nowy plik i zamknąć bieżący dokument? Upewnij się, że pobrano jego kopię.')) return;
    busy(true);
    status('Otwieram plik lokalnie…');
    try {
      FS.writeFile('/tmp/pagevm/in.' + ext, new Uint8Array(await file.arrayBuffer()));
      pending = {name:file.name, ext};
      port.postMessage({cmd:'open', ext});
    } catch (e) {
      busy(false);
      status(e.message, true);
    }
  }

  async function init() {
    ui('title').textContent = params.get('prepare')==='1'?'Instalacja offline':label[kind] + ' w przeglądarce';
    for (const [k,v] of Object.entries(label)) ui('new'+v).onclick=e=>{
      if(!port||e.metaKey||e.ctrlKey)return;
      e.preventDefault();
      if(ui('save').disabled||ui('actions').hidden)return;
      if(changed&&!confirm('Zamknąć dokument? Upewnij się, że pobrano jego kopię.'))return;
      busy(true);
      port.postMessage({cmd:'new',kind:k});
    };
    ui('retry').onclick = () => location.reload();
    ui('open').onclick = () => ui('input').click();
    ui('save').onclick = () => {
      busy(true);
      status('Przygotowuję kopię…');
      port.postMessage({cmd:'save', ext:ui('format').value});
    };
    ui('input').onchange = e => {
      const file = e.target.files[0];
      e.target.value = '';
      open(file);
    };
    for (const evt of ['keydown', 'pointerdown', 'paste', 'drop']) {
      canvas.addEventListener(evt, () => { changed = true; }, true);
    }
    window.addEventListener('beforeunload', e => {
      if (changed) { e.preventDefault(); e.returnValue = true; }
    });
    if (!await isolate()) return;
    files = await (await fetch('./assets.json')).json();
    cache = await caches.open(engine);
    ui('persist').onclick = async () => {
      try {
        const accepted = await navigator.storage.persist();
        ui('retention').textContent = accepted ? 'Przeglądarka przyznała trwałe miejsce. Możesz nadal wyczyścić dane witryny ręcznie.' : 'Brak zgody na trwałe miejsce. Przeglądarka może usunąć silnik.';
      } catch {
        ui('retention').textContent = 'Ta przeglądarka nie udostępnia trwałego miejsca.';
      }
    };
    ui('install').onclick = () => start('cdn').catch(fail);
    ui('local').onclick = () => start('local').catch(fail);
    await start();
  }
  return {init, fail};
})();
Office.init().catch(Office.fail);
