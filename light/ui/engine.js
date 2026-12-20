const $=id=>document.getElementById(id);
const esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const defs={
 sheet:['Arkusz','Dwie kolumny CSV z kwotami','M3 4h18v16H3z M3 9h18M3 14h18M10 4v16'],
 chart:['Wykres','Porównanie kwot z arkusza','M4 20V9h3v11z M11 20V4h3v16z M18 20v-7h3v7z'],
 notes:['Notatnik','Raport i własny tekst','M5 3h10l4 4v14H5z M9 11h6M9 15h6'],
 terminal:['Terminal','Powłoka poleceń PageVM','M4 6l6 6-6 6M12 18h8'],
 timer:['Minutnik','Odliczanie czasu pracy','M20 13a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 13l4-3M10 2h4'],
 reader:['Czytnik','Odczyt tekstu z notatnika','M4 4h6l2 2 2-2h6v15h-6l-2 2-2-2H4z M12 6v14'],
 browser:['Chromium','Izolowana przeglądarka HTTPS','M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18 M12 3q-8 9 0 18M12 3q8 9 0 18'],
 writer:['Writer','LibreOffice • edytor tekstu','M5 3h14v18H5z M9 8h6 M9 12h6 M9 16h6'],
 calc:['Calc','LibreOffice • arkusz','M3 4h18v16H3z M3 9h18M3 14h18M10 4v16']
};
const nativeApps=conf.internal?['browser',...(conf.office?['writer','calc']:[])]:[];
const titles={sheet:'Budżet projektu',chart:'Struktura wydatków',notes:'Notatnik',terminal:'Terminal PageVM',reader:'Czytnik',timer:'Minutnik'};
const sample='Kategoria;Kwota\nMateriały;640\nTransport;240\nNarzędzia;320\nHosting;80\nDruk;120';
const money=n=>(n/100).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+' zł';
const colors=['#5946d1','#139e86','#fa9660','#749df1','#b47be6'];
const fail=message=>{throw new Error(message)};
const encode=x=>new TextEncoder().encode(x);
const seed=conf.seed;
delete conf.seed;
const keyName='pagevm.light.v1'+(seed?'.'+seed.id:'');
let saved=false,voice=false,view='sheet',events=[],lastSteps=[],savedText='',terminalLines=[],timerEnd=0;
let state={apps:['sheet','chart','notes','terminal'],packages:[],csv:sample,note:'',personal:'',reportCSV:'',total:null};
const demo=[{op:'open',app:'sheet'},{op:'sum'},{op:'plot'},{op:'note'},{op:'speak'}];
const aliases={arkusz:'sheet',arkusza:'sheet',sheet:'sheet',wykres:'chart',chart:'chart',notatnik:'notes',notes:'notes',terminal:'terminal',minutnik:'timer',timer:'timer',czytnik:'reader',reader:'reader',browser:'browser',przeglądarka:'browser',przeglądarkę:'browser',chromium:'browser',calc:'calc',writer:'writer'};
const help='Polecenia • apps · open sheet · sum · plot · note · speak · demo · install timer · help';
const norm=t=>t.trim().toLocaleLowerCase('pl').replace(/[.!?]+$/,'').replace(/\s+/g,' ');
function parseDSL(text){
 if(typeof text!=='string'||text.length>4000)fail('Polecenie musi być krótkim tekstem.');
 const chunks=norm(text).split(/\s*(?:;|,|\bnastępnie\b|\bpotem\b|\bi\b)\s*/).filter(Boolean);
 if(!chunks.length||chunks.length>12)fail('Podaj od 1 do 12 działań.');
 return chunks.flatMap(t=>{
  if(/^(demo|raport|uruchom raport|zrób raport|uruchom pokaz|podsumuj wydatki|przygotuj raport)$/.test(t))return demo;
  if(/^(pomoc|help)$/.test(t))return [{op:'help'}];
  if(/^(apps|list|aplikacje|pokaż aplikacje)$/.test(t))return [{op:'list'}];
  if(/^(sum|suma|zsumuj|policz sumę|policz wydatki|zsumuj kwoty|podsumuj)$/.test(t))return [{op:'sum'}];
  if(/^(plot|wykres|narysuj wykres|pokaż wykres)$/.test(t))return [{op:'plot'}];
  if(/^(note|zapisz wynik|zapisz notatkę|zapisz raport|zapisz wynik w notatniku)$/.test(t))return [{op:'note'}];
  if(/^(speak|odczytaj|odczytaj wynik|przeczytaj wynik|powiedz wynik)$/.test(t))return [{op:'speak'}];
  const m=/^(open|otwórz|pokaż|uruchom|install|zainstaluj) (.+)$/.exec(t);
  if(m&&Object.hasOwn(aliases,m[2]))return [{op:['install','zainstaluj'].includes(m[1])?'install':'open',app:aliases[m[2]]}];
  fail('Nie rozpoznano polecenia. Wpisz „help” lub „raport”.');
 });
}
let lastCSV,cache;
function parseCSV(csv){
 if(csv===lastCSV)return cache;
 if(typeof csv!=='string'||csv.length>200000)fail('CSV może mieć najwyżej 200 000 znaków.');
 const lines=csv.replace(/^\uFEFF/,'').trim().split(/\r?\n/).filter(s=>s.trim());
 if(lines.length<2||lines.length>2001)fail('CSV wymaga nagłówka i 1–2000 wierszy.');
 const sep=lines[0].includes(';')?';':',';
 if(lines[0].split(sep).length!==2||lines[0].split(sep).some(h=>!h.trim()||/^[=+@-]|["\x00-\x1f]/.test(h.trim())))fail('Podaj nagłówek i dwie kolumny CSV.');
 const rows=lines.slice(1).map((s,i)=>{
  const pair=s.split(sep).map(v=>v.trim());
  if(pair.length!==2||!pair[0]||pair[0].length>100||/^[=+@-]|["\x00-\x1f]/.test(pair[0])||!/^\d{1,8}([.,]\d{1,2})?$/.test(pair[1]))fail('Wiersz '+(i+2)+' wymaga nazwy i kwoty od 0 do 99 999 999,99 zł.');
  return [pair[0],Math.round(Number(pair[1].replace(',','.'))*100)];
 });
 cache={rows,total:rows.reduce((n,x)=>n+x[1],0)};lastCSV=csv;return cache;
}
function plotCSV(csv){
 const values=parseCSV(csv);
 if(!values.sorted)values.sorted=[...values.rows].sort((a,b)=>b[1]-a[1]);
 return values.sorted;
}
function summary(s){const {rows,total}=parseCSV(s.csv);return 'Łączne wydatki wynoszą '+money(total)+'. Liczba pozycji: '+rows.length+'. Największa kwota to '+money(Math.max(...rows.map(r=>r[1])))+'.'}
async function sha(text){
 if(!globalThis.crypto?.subtle)fail('Import wymaga Web Crypto. Otwórz przez ./pagevm lub HTTPS.');
 const b=await crypto.subtle.digest('SHA-256',encode(text));return Array.from(new Uint8Array(b),v=>v.toString(16).padStart(2,'0')).join('');
}
function checkURL(s){
 const u=new URL(s);
 if(!/^https:\/\/[a-z0-9.-]+(?::443)?(?:\/|$)/i.test(s)||s.length>2048||/[\\?#\s\x00-\x1f\x7f]/.test(s)||u.username||u.password||u.port||!/^([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]+)$/i.test(u.hostname)||/\.(local|localhost|internal|invalid|lan|test|home|example|onion|arpa|corp)$/i.test(u.hostname))fail('Podaj publiczny adres HTTPS bez poświadczeń, parametrów i fragmentu.');
}
async function checkPackage(p){
 if(!p||Object.keys(p).sort().join()!=='content,kind,name,schema,sha256'||p.schema!=='pagevm.pageapp/1'||!['csv','html','url','text','markdown'].includes(p.kind)||typeof p.content!=='string'||typeof p.name!=='string'||!p.name||p.name.trim()!==p.name||['.','..'].includes(p.name)||[...p.name].length>80||/[\/\\:\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(p.name))fail('Nieprawidłowa paczka aplikacji.');
 if(!p.content||encode(p.content).length>1048576||encode(JSON.stringify(p)).length>2097152||/^(MZ|\x7fELF|PK\x03\x04)|[\0-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/.test(p.content))fail('Plik binarny lub przekroczony limit 1 MiB.');
 if(p.kind==='url')checkURL(p.content);
 if(p.sha256!==await sha(p.content))fail('Niezgodna suma SHA-256.');
 return p;
}
async function pack(name,kind,content){return checkPackage({schema:'pagevm.pageapp/1',name,kind,content,sha256:await sha(content)})}
function storeState(){
 try{localStorage.setItem(keyName,JSON.stringify(state));saved=true}catch{saved=false}
 $('persistence').textContent=saved?'Zapis w tej przeglądarce • eksportuj ważne pliki':'Tylko w pamięci • zrób eksport przed zamknięciem';
}
function describe(){return {...conf,apps:[...state.apps,...nativeApps],files:state.packages.map(p=>({id:'p-'+p.sha256,name:p.name,kind:p.kind})),speechIn:!!(window.SpeechRecognition||window.webkitSpeechRecognition),speechOut:'speechSynthesis' in window}}
function record(label){events.unshift({time:new Date().toISOString(),label});events.length=Math.min(80,events.length)}
function good(text,error=false){$('answer').textContent=text;$('answer').className=error?'error':''}
function speak(text){
 if(!voice)return 'Głos wyłączony. Wynik w tekście.';
 if(!window.speechSynthesis||!window.SpeechSynthesisUtterance)return 'Brak syntezy mowy. Wynik w tekście.';
 const u=new SpeechSynthesisUtterance(text.slice(0,2000));u.lang='pl-PL';
 const local=speechSynthesis.getVoices().find(v=>v.localService&&v.lang.toLowerCase().startsWith('pl'));
 if(!local)return 'Brak lokalnego głosu polskiego. Wynik w tekście.';
 u.voice=local;u.onerror=()=>good('Synteza przerwana. '+text,true);
 speechSynthesis.cancel();speechSynthesis.speak(u);return 'Przekazano do syntezatora.';
}
function openPkg(s,id){return s.packages.find(p=>'p-'+p.sha256===id)}
async function perform(plan){
 if(!plan||Object.keys(plan).join()!=='steps'||!Array.isArray(plan.steps)||!plan.steps.length||plan.steps.length>12)fail('Oczekiwano planu 1–12 kroków.');
 const steps=plan.steps.flatMap(k=>{
  if(!k||!conf.operations.includes(k.op))fail('Niedozwolona operacja.');
  const fields={command:'op,text',set_csv:'op,text',open:'app,op',install:'app,op',import:'op,package'};
  if(Object.keys(k).sort().join()!==(fields[k.op]||'op'))fail('Niepoprawne parametry.');
  return k.op==='command'?parseDSL(k.text):k.op==='demo'?demo:[k];
 });
 if(steps.length>12)fail('Maksymalnie 12 kroków.');
 const next={...state,apps:[...state.apps],packages:[...state.packages]};
 let tab=view,log=[],msg='',speech=false,changed=false;
 for(const k of steps){
  const op=k.op;
  if(op==='open'||op==='install'){
   if(typeof k.app!=='string')fail('Nieznana aplikacja.');
   const p=openPkg(next,k.app);
   if(op==='install'&&!conf.apps.includes(k.app))fail('Nie ma takiej aplikacji w katalogu.');
   if(op==='open'&&!next.apps.includes(k.app)&&!nativeApps.includes(k.app)&&!p)fail('Brak aplikacji. Sprawdź katalog.');
   if(!p&&!next.apps.includes(k.app)&&op==='install'){next.apps.push(k.app);changed=true}
   tab=k.app;msg=(op==='install'?'Dodano dostęp do aplikacji • ':'Wybrano • ')+(p?p.name:defs[k.app][0]);log.push(p?'Wybrano plik':msg);
  }else if(op==='set_csv'){
   parseCSV(k.text);next.csv=k.text;next.total=null;changed=true;tab='sheet';log.push(msg='Wczytano arkusz');
  }else if(op==='import'){
   const p=await checkPackage(k.package);
   if(next.packages.length>=32&&!openPkg(next,'p-'+p.sha256))fail('Limit 32 plików. Usuń niepotrzebne kopie w katalogu.');
   if(!openPkg(next,'p-'+p.sha256)){next.packages.push(p);changed=true}
   tab='p-'+p.sha256;log.push(msg='Dodano plik do katalogu');
  }else if(op==='rows'){log.push(msg='Pobrano wiersze do raportu')}
  else if(op==='snapshot'){msg=summary(next)}
  else if(op==='help')msg=help;
  else if(op==='list')msg=[...next.apps,...nativeApps].join(' · ');
  else if(op==='sum'){next.total=parseCSV(next.csv).total;changed=true;log.push('Obliczono sumę');msg='Suma • '+money(next.total)}
  else if(op==='plot'){plotCSV(next.csv);tab='chart';log.push(msg='Przygotowano wykres')}
  else if(op==='note'){next.note=summary(next);next.reportCSV=next.csv;tab='notes';changed=true;log.push('Zapisano raport');msg=next.note}
  else if(op==='speak'){speech=true;msg=summary(next)}
  else fail('Nieobsługiwana operacja');
 }
 state=next;view=tab;lastSteps=steps.map(s=>s.op);
 if(changed)storeState();
 if(speech){const status=speak(msg);log.push(status);msg+=' '+status}
 if(steps.length===1&&steps[0].op==='sum'&&!view.startsWith('p-')&&view!=='terminal')view='sheet';
 for(const item of log)record(item);
 terminalLines.push([steps.map(s=>s.op+(s.app?' '+s.app:'')).join(' → '),msg]);
 if(terminalLines.length>30)terminalLines.shift();
 render();good(msg);
 return {ok:true,active:view,steps:[...lastSteps],...(lastSteps.includes('rows')?{rows:parseCSV(state.csv).rows.map(row=>[...row])}:{}),amountCents:parseCSV(state.csv).total,message:msg,persisted:saved};
}
let tail=Promise.resolve();
function run(plan){
 const obj=typeof plan==='string'?{steps:[{op:'command',text:plan}]}:JSON.parse(JSON.stringify(plan));
 const pending=tail.then(()=>perform(obj));
 tail=pending.catch(e=>good(e.message,true));return pending;
}
const execute=plan=>run(plan).catch(e=>good(e.message,true));
const one=(op,props={})=>execute({steps:[{op,...props}]});
window.PageVM=Object.freeze({describe,run,plan:text=>({steps:JSON.parse(JSON.stringify(parseDSL(text)))}),events:()=>events.map(x=>({...x}))});
