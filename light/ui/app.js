function icon(id){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+defs[id][2]+'"/></svg>'}
const btn=(id,label,c='')=>'<button id="'+id+'" class="'+c+'">'+label+'</button>';
function download(name,content,type='application/json'){
 const a=document.createElement('a');const url=URL.createObjectURL(new Blob([content],{type}));a.download=name;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),1200);
}
function modal(title,body){$('modalTitle').textContent=title;$('modal').innerHTML=body;if(!$('dialog').open)$('dialog').showModal()}
function dismiss(){$('dialog').close()}
$('close').onclick=dismiss;
function editor(){
 modal('Edytuj dane','<p>CSV z nagłówkiem. Każdy wiersz zawiera nazwę oraz kwotę bez symbolu waluty. Użyj średnika jako separatora.</p><textarea id="csv" spellcheck="false" aria-label="CSV"></textarea><p id="issue"></p><div class="row">'+btn('accept','Zastosuj','primary')+btn('example','Wstaw przykład')+'</div>');
 $('csv').value=state.csv;
 $('example').onclick=()=>$('csv').value=sample;
 $('accept').onclick=async()=>{try{await run({steps:[{op:'set_csv',text:$('csv').value}]});dismiss()}catch(e){$('issue').textContent=e.message}};
}
function nav(){
 $('tabs').innerHTML=[...state.apps,...nativeApps].map(id=>'<button class="'+(view===id?'on':'')+'" data-tab="'+id+'">'+icon(id)+esc(defs[id][0])+'</button>').join('')+state.packages.map((p,i)=>'<button data-file="'+i+'" class="'+(view==='p-'+p.sha256?'on':'')+'">'+esc(p.name.slice(0,22))+'</button>').join('');
 $('tabs').querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>one('open',{app:b.dataset.tab}));
 $('tabs').querySelectorAll('[data-file]').forEach(b=>b.onclick=()=>one('open',{app:'p-'+state.packages[b.dataset.file].sha256}));
 const active=$('tabs').querySelector('.on');if(active)$('tabs').scrollLeft=Math.max(0,active.offsetLeft-$('tabs').offsetLeft-$('tabs').clientWidth+active.offsetWidth+10);
}
function render(){
 nav();
 const file=openPkg(state,view),native=nativeApps.includes(view),d=$('surface'),{rows,total}=parseCSV(state.csv);
 document.body.classList.toggle('desktopMode',native);
 $('back').hidden=!native;
 $('title').textContent=file?file.name:titles[view]||'Pulpit';
 $('stepper').innerHTML=[['sum','Arkusz • suma'],['plot','Wykres • porównanie'],['note','Notatnik • raport'],['speak','Głos • opcjonalny odczyt']].map(([op,label],i)=>{
 const done=lastSteps.includes(op)&&(op!=='speak'||events[0]?.label==='Przekazano do syntezatora.');
 return '<li class="'+(done?'done':'')+'"><b>'+(done?'✓':i+1)+'</b>'+label+'</li>'}).join('');
 $('events').innerHTML=events.slice(0,3).map(e=>'<div><span>'+esc(e.label)+'</span><time>'+new Date(e.time).toLocaleTimeString('pl-PL')+'</time></div>').join('')||'Otwórz aplikację lub uruchom raport.';
 if(native){
   d.innerHTML='<iframe title="Pulpit noVNC" id="desktop" src="http://127.0.0.1:8079/?app='+view+'"></iframe>';return;
 }
 if(file){
  d.innerHTML='<div class="section"><div class="spread"><b>'+esc(file.name)+'</b><span class="chip">'+esc(file.kind)+'</span></div><div id="preview"></div></div>';
  const dest=$('preview');
  if(file.kind==='html'){
   dest.innerHTML='<p>Uruchamiaj wyłącznie własne lub zaufane pliki. Skrypty działają w wydzielonej ramce, która nie ma dostępu do danych pracowni. Nie jest to izolacja całego komputera.</p>'+btn('launch','Uruchom HTML','primary');
   $('launch').onclick=()=>{
    dest.innerHTML='<div class="row">'+btn('shareAmount','Przekaż tylko sumę')+'<span id="received"></span></div><p></p><iframe title="Aplikacja HTML" id="plugin" sandbox="allow-scripts" referrerpolicy="no-referrer"></iframe>';
    $('plugin').srcdoc='<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'; frame-src \'none\'; connect-src \'none\'">'+file.content;
    $('shareAmount').onclick=()=>{
     $('plugin').contentWindow.postMessage({type:'pagevm.total.v1',amountCents:total,currency:'PLN'},'*');
     $('received').textContent='Przekazano '+money(total);record('Przekazano sumę do ramki');
    };
   };
  }else if(file.kind==='url'){
    checkURL(file.content);
    dest.innerHTML='<p>Skrót do witryny. Po kliknięciu otworzy się w osobnej karcie.</p><a target="_blank" rel="noopener noreferrer" href="'+esc(file.content)+'">'+esc(file.content)+'</a>';
  }else{
    dest.innerHTML='<pre>'+esc(file.content.slice(0,24000))+'</pre>'+(file.content.length>24000?'Podgląd pierwszych 24 000 znaków.':'')+(file.kind==='csv'?btn('usecsv','Zastąp dane arkusza','primary'):'');
    if($('usecsv'))$('usecsv').onclick=()=>one('set_csv',{text:file.content});
  }
  return;
 }
 if(view==='sheet'){
   const max=Math.max(...rows.map(r=>r[1]),1);
   d.innerHTML='<div class="section spread"><h2>Wydatki <span class="chip">'+rows.length+' poz.</span></h2>'+btn('edit','Edytuj CSV')+'</div><div class="scroll"><table><thead><tr><th>Lp.</th><th>Kategoria</th><th>Porównanie</th><th>Kwota</th></tr></thead><tbody>'+rows.map(([n,v],i)=>'<tr><td>'+(i+1)+'</td><td>'+esc(n)+'</td><td><div class="scale"><i style="width:'+(v/max*100)+'%;background:'+colors[i%5]+'"></i></div></td><td>'+money(v)+'</td></tr>').join('')+'</tbody></table></div><div class="sum"><span>Suma wydatków</span><b id="total">'+money(total)+'</b></div><div class="section"><div class="row">'+btn('plot','Pokaż wykres')+btn('write','Zapisz w notatniku')+'</div></div>';
   $('edit').onclick=editor;$('plot').onclick=()=>one('plot');$('write').onclick=()=>one('note');
 }else if(view==='chart'){
   const sorted=plotCSV(state.csv),max=Math.max(1,sorted[0][1]);
   d.innerHTML='<div class="section"><div class="spread"><h2>Kwoty malejąco</h2><b>'+money(total)+'</b></div><p>Źródło • bieżący arkusz</p><div class="scroll">'+sorted.map(([n,v],i)=>'<div class="spread"><span>'+esc(n)+'</span><b>'+money(v)+'</b></div><div class="bar"><i style="width:'+(v*100/max)+'%;background:'+colors[i%5]+'"></i></div>').join('')+'</div>'+btn('write','Zapisz podsumowanie','primary')+'</div>';
   $('write').onclick=()=>one('note');
 }else if(view==='notes'||view==='reader'){
  d.innerHTML='<div class="section"><h2>Podsumowanie wydatków</h2><p id="summary">'+esc(state.note||'Utwórz raport na podstawie bieżącego arkusza.')+'</p>'+(state.note&&state.reportCSV!==state.csv?'<p>Arkusz zmienił się po utworzeniu raportu.</p>':'')+'<div class="row">'+btn('write','Odśwież wynik')+btn('read','Odczytaj głosem')+'</div></div><div class="section"><h3>Moje notatki</h3><p></p>'+(view==='notes'?'<textarea id="editor" maxlength="20000" aria-label="Moje notatki" placeholder="Dopisz komentarz do raportu…"></textarea>':'<pre>'+esc(state.personal||'Brak dodatkowych notatek.')+'</pre>')+'</div>';
  if(state.note&&state.reportCSV===state.csv){
   const series=plotCSV(state.csv).slice(0,5),max=Math.max(1,series[0][1]);
   $('summary').insertAdjacentHTML('afterend','<div id="reportGraph" aria-label="Największe wydatki">'+series.map(([name,value],i)=>'<div><span>'+esc(name)+'</span><div class="scale"><i style="width:'+(value*100/max)+'%;background:'+colors[i]+'"></i></div><b>'+money(value)+'</b></div>').join('')+'</div>');
  }
  $('write').onclick=()=>one('note');$('read').onclick=()=>{toggleVoice(true);good(speak([state.note,state.personal].filter(Boolean).join(' ')||summary(state)))};
  if($('editor')){$('editor').value=state.personal;$('editor').oninput=e=>{state.personal=e.target.value;storeState()}}
 }else if(view==='terminal'){
  d.innerHTML='<div class="section"><h2>Powłoka PageVM</h2><p>Wpisz polecenie na dole. Powłoka obsługuje wyłącznie DSL PageVM.</p><div class="console"><div>'+help+'</div>'+terminalLines.map(([s,r])=>'<div><i>pagevm › '+esc(s)+'</i><br>'+esc(r)+'</div>').join('')+'</div></div>';
  const c=d.querySelector('.console');c.scrollTop=c.scrollHeight;$('text').focus();
 }else if(view==='timer'){
  d.innerHTML='<div class="section center"><h2>Minutnik</h2><p>Po zakończeniu odliczania wróć do raportu.</p><div id="time" class="timer"></div>'+btn('startTimer','Start • 5 min','primary')+' '+btn('cancelTimer','Zatrzymaj')+'</div>';
  $('startTimer').onclick=()=>{timerEnd=Date.now()+300000;tick()};$('cancelTimer').onclick=()=>{timerEnd=0;tick()};tick();
 }
}
function tick(){
 if(timerEnd&&timerEnd<=Date.now()){timerEnd=0;good('Czas minął.');if(voice)speak('Czas minął.')}
 if($('time')){const v=timerEnd?Math.ceil((timerEnd-Date.now())/1000):300;$('time').textContent=[Math.floor(v/60),v%60].map(s=>String(s).padStart(2,'0')).join(':')}
}
setInterval(tick,1000);
function catalog(){
 const entries=[...conf.apps,...nativeApps];
 modal('Aplikacje i pliki','<p>Dodaj narzędzia z pakietu lub przenieś własny plik. Wbudowane narzędzia działają lokalnie.</p>'+entries.map(id=>'<div class="item"><div><b>'+esc(defs[id][0])+'</b><p>'+esc(defs[id][1])+'</p></div><button data-add="'+id+'">'+(state.apps.includes(id)||nativeApps.includes(id)?'Otwórz':'Dodaj')+'</button></div>').join('')+
 state.packages.map((p,i)=>'<div class="item"><div><b>'+esc(p.name)+'</b><p>'+esc(p.kind)+'</p></div><div class="tools"><button data-pkg="'+i+'">Otwórz</button><button data-remove="'+i+'">Usuń</button></div></div>').join('')+
 '<div class="row">'+btn('upload','Importuj plik','primary')+btn('bookmark','Dodaj skrót HTTPS')+'</div><p>HTML, TXT, MD, CSV i .pageapp.json. Do 1 MiB treści na plik.</p>'+(!conf.internal?'<p>Chromium z noVNC i LibreOffice są dostępne po uruchomieniu profilu Docker.</p><code>./pagevm desktop --office</code>':''));
 const all=(q,fn)=>$('modal').querySelectorAll(q).forEach(b=>b.onclick=()=>fn(b.dataset));
 all('[data-add]',({add})=>{dismiss();one(state.apps.includes(add)||nativeApps.includes(add)?'open':'install',{app:add})});
 all('[data-pkg]',({pkg})=>{dismiss();one('open',{app:'p-'+state.packages[pkg].sha256})});
 all('[data-remove]',({remove})=>{if(confirm('Usunąć plik z pracowni?')){const [p]=state.packages.splice(+remove,1);if(view==='p-'+p.sha256)view='sheet';storeState();render();catalog()}});
 $('upload').onclick=()=>{dismiss();$('file').click()};
 $('bookmark').onclick=async()=>{const url=prompt('Publiczny adres HTTPS bez parametrów','https://example.org');if(!url)return;try{checkURL(url);const p=await pack(new URL(url).hostname,'url',url);dismiss();one('import',{package:p})}catch(e){alert(e.message)}};
}
$('catalog').onclick=catalog;
$('load').onclick=()=>$('file').click();
$('file').onchange=async e=>{
 const f=e.target.files[0];e.target.value='';if(!f)return;
 try{
  if(f.size>2097152)fail('Plik przekracza 2 MiB.');
  const t=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
  if(f.name.toLowerCase().endsWith('.pageapp.json'))return one('import',{package:JSON.parse(t)});
  if(f.name.toLowerCase().endsWith('.json')){
   const plan=JSON.parse(t);
   if(!Array.isArray(plan.steps)||plan.steps.length>12||!plan.steps.every(s=>['open','sum','plot','note','speak','list','help','demo','install'].includes(s.op)))fail('Ten plik nie jest planem dopuszczonym do importu.');
   modal('Podgląd planu','<pre>'+esc(JSON.stringify(plan,null,2))+'</pre>'+btn('applyPlan','Wykonaj plan','primary'));
   $('applyPlan').onclick=()=>{dismiss();execute(plan)};return;
  }
  const kind=({html:'html',htm:'html',md:'markdown',markdown:'markdown',txt:'text',csv:'csv'})[f.name.split('.').pop().toLowerCase()];
  if(!kind)fail('Obsługiwane są HTML, CSV, MD, TXT oraz paczki PageVM. Program natywny wymaga zgodnego systemu.');
  const p=await pack(f.name.replace(/\.[^.]+$/,''),kind,t);await one('import',{package:p});
 }catch(err){good(err.message,true)}
};
$('save').onclick=async()=>{
 const p=openPkg(state,view);
 if(p)return download(p.sha256.slice(0,10)+'.pageapp.json',JSON.stringify(p));
 const note=state.note+'\n'+state.personal;
 modal('Eksportuj','<p>Pliki pozostają na Twoim urządzeniu. Pobrany raport zawiera też własne notatki.</p><div class="row">'+btn('dlCSV','Dane CSV')+btn('dlText','Raport TXT')+btn('dlApp','Arkusz .pageapp.json')+btn('dlPlan','Plan raportu JSON')+'</div>');
 $('dlCSV').onclick=()=>download('wydatki.csv',state.csv,'text/csv;charset=utf-8');
 $('dlText').onclick=()=>download('raport.txt',note.trim()||summary(state),'text/plain;charset=utf-8');
 $('dlPlan').onclick=()=>download('raport.plan.json',JSON.stringify({steps:demo},null,2));
 $('dlApp').onclick=async()=>{try{download('wydatki.pageapp.json',JSON.stringify(await pack('Wydatki','csv',state.csv)))}catch(e){dismiss();good(e.message,true)}};
};
$('history').onclick=()=>download('zdarzenia.json',JSON.stringify({scope:conf.scope,events},null,2));
$('systems').onclick=()=>modal('Połączenia','<p>Tryb pracy • '+esc($('mode').textContent)+'</p><p>Akcje lokalne wykonuje API JavaScript <code>PageVM.run("raport")</code>. Włącz most CLI poleceniem <code>./pagevm</code> na komputerze.</p><h3>Usługi opcjonalne</h3><p>Dostępne jest sprawdzanie metadanych CoTutorial, PersonAuth, Lockerless, TellMesh i OQLLM przez CLI. Logowanie, przekazywanie haseł i zdalne sterowanie nie są aktywne.</p><code>./pagevm connect metadata all</code><p>Sprawdź dokument INTEGRACJE.md. Żadne dane nie są wysyłane do tych usług automatycznie.</p><div class="row">'+btn('contract','Pobierz opis funkcji')+'</div>');
$('systems').addEventListener('click',()=>$('contract').onclick=()=>download('pagevm-capabilities.json',JSON.stringify(describe(),null,2)));
$('help').onclick=()=>modal('Polecenia','<p>Wpisz tekst lub użyj mikrofonu. Kliknięcie przykładu wstawia go do pola.</p>'+['podsumuj wydatki','otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik','otwórz terminal','install timer','apps','sum; plot; note'].map(s=>'<div class="item"><button class="link suggest" style="white-space:normal;text-align:left">'+s+'</button></div>').join('')+'<p>Wypowiedziane komendy mogą być przetwarzane przez dostawcę przeglądarki. Użyj tekstu do pracy bez sieci.</p>');
$('modal').addEventListener('click',e=>{if(e.target.matches('.suggest')){$('text').value=e.target.textContent;dismiss();$('text').focus()}});
$('command').onsubmit=e=>{e.preventDefault();const s=$('text').value;if(s.trim()){savedText=s;$('text').value='';execute(s)}};
$('text').onkeydown=e=>{if(e.key==='ArrowUp'&&!e.target.value)e.target.value=savedText};
$('demo').onclick=()=>one('demo');
function toggleVoice(on){voice=on;$('voice').textContent=on?'Głos wł.':'Głos wył.';$('voice').setAttribute('aria-pressed',String(on));if(!on)window.speechSynthesis?.cancel();else window.speechSynthesis?.getVoices()}
$('voice').onclick=()=>{toggleVoice(!voice);good(voice?'Do odczytu potrzebny jest lokalny polski głos.':'Odczyt wyłączony.')};
let rec;
$('mic').onclick=()=>{
 if(rec){rec.stop();return}
 const R=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!R){good('Ta przeglądarka nie udostępnia rozpoznawania mowy. Użyj tekstu.',true);return}
 modal('Rozpoznawanie mowy','<p>Przeglądarka może przekazać dźwięk do swojego dostawcy. Nie dyktuj haseł. Możesz wymagać pracy na urządzeniu, jeśli przeglądarka i pakiet pl-PL to obsługują.</p><div class="row">'+btn('localSpeech','Tylko lokalnie','primary')+btn('webSpeech','Usługa przeglądarki')+'</div>');
 const start=local=>{
  dismiss();
  try{
   rec=new R();if(local){if(!('processLocally' in rec))fail('Brak lokalnego STT. Pozostaje wpisanie tekstu.');rec.processLocally=true}
   rec.lang='pl-PL';rec.interimResults=false;rec.continuous=false;
   rec.onend=()=>{$('mic').classList.remove('live');rec=null};
   rec.onerror=e=>good('STT • '+e.error+'. Wpisz polecenie ręcznie.',true);
   rec.onresult=e=>{$('text').value=e.results[0][0].transcript;good('Sprawdź transkrypcję i zatwierdź Enterem.');$('text').focus()};
   rec.start();$('mic').classList.add('live');good('Słucham…');
  }catch(e){rec=null;good(e.message,true)}
 };
 $('localSpeech').onclick=()=>start(true);$('webSpeech').onclick=()=>start(false);
};
$('back').onclick=()=>one('open',{app:'sheet'});
window.addEventListener('message',e=>{
 if(e.origin==='http://127.0.0.1:8079'&&$('desktop')&&e.source===$('desktop').contentWindow&&e.data?.type==='pagevm.desktop.close')$('back').click();
 if(e.origin==='null'&&$('plugin')&&e.source===$('plugin').contentWindow&&e.data?.type==='pagevm.result.v1'&&typeof e.data.text==='string')$('received').textContent='Odpowiedź aplikacji • '+e.data.text.slice(0,160);
});
async function bridge(){
 if(!conf.bridge)return;
 let token=location.hash.slice(1);
 try{
  if(token){sessionStorage.setItem('pagevm.key',token);history.replaceState(null,'','/')}
  else token=sessionStorage.getItem('pagevm.key');
 }catch{}
 if(!token){$('mode').textContent='Bez połączenia CLI';return}
 const client=crypto.randomUUID();
 const post=async(path,obj)=>{
  const response=await fetch('/v1/'+path,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(obj),redirect:'error'});
  if(!response.ok)throw Error(response.status);return response.json();
 };
 async function poll(){
  let delay=1600;
  try{
    const t=await post('next',{client});$('mode').textContent='CLI połączone';
    if(t.id){
     let result;try{result=await run(t.plan)}catch(e){result={ok:false,error:e.message}}
     await post('ack',{client,id:t.id,result});
    }
    delay=0;
  }catch(e){$('mode').textContent=String(e.message)==='409'?'Steruje inna karta':'CLI rozłączone'}
  setTimeout(poll,delay);
 }
 await poll();
}
async function boot(){
 let valid=true;
 if(seed){
  try{
   const data=new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(atob(seed.body),c=>c.charCodeAt(0)));
   if(await sha(data)!==seed.id)fail('Niespójna zawartość pliku.');
   const pkgs=JSON.parse(data);
   if(!Array.isArray(pkgs)||pkgs.length>16)fail('Nieprawidłowa liczba plików.');
   for(const p of pkgs)await checkPackage(p);
   state.packages=pkgs;
   const csv=pkgs.find(p=>p.kind==='csv');
   if(csv){try{parseCSV(csv.content);state.csv=csv.content}catch{good('CSV czeka w katalogu. Arkusz zawiera przykład.',true)}}
   if(!$('answer').textContent)good('Własne pliki znajdziesz na pasku aplikacji. Kliknij ich nazwy, aby je otworzyć.');
  }catch(e){valid=false;good('Nie wczytano zestawu. '+e.message,true)}
 }
 try{
  const s=JSON.parse(localStorage.getItem(keyName));
  if(s){
   parseCSV(s.csv);
   if(!Array.isArray(s.apps)||!s.apps.every(id=>conf.apps.includes(id))||!Array.isArray(s.packages)||s.packages.length>32||!['personal','note','reportCSV'].every(k=>typeof s[k]==='string'))fail('Nieprawidłowy zapis');
   for(const p of s.packages)await checkPackage(p);state=s;
  }
 }catch(e){valid=false;$('persistence').textContent='Problem z pamięcią • zrób eksport przed zamknięciem';good('Nie wczytano poprzedniej sesji. Sprawdź ustawienia pamięci przeglądarki.',true)}
 $('mode').textContent=conf.internal?'Pulpit Docker':conf.bridge?'Most lokalny':'W tej przeglądarce';
 if(!$('answer').textContent)good('Wpisz „raport” lub uruchom przykład na danych z arkusza.');
 if(valid)storeState();render();document.body.dataset.ready='true';window.pagevmReadyMs=performance.now();bridge();
}
boot();
