import {createSession} from './autonomy.mjs';
const $=id=>document.getElementById(id);
const base=new URL('.',import.meta.url);
export function setup({engine,read,notify,execute,remote=null,lock,reset,working}){
 const desktop=engine==='desktop',session=createSession(engine,remote);
 const style=document.createElement('style');
 style.textContent=`
 #auto-dialog,#auto-bar{font:14px/1.44 system-ui,sans-serif;color:#202841}
 #auto-bar{margin:9px 0;padding:10px;border:1px solid #d5d9ee;border-radius:12px;background:#f7f8ff}
 #auto-bar [hidden],#auto-dialog [hidden]{display:none!important}
 #auto-bar .auto-row,#auto-dialog .auto-row{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
 #auto-bar button,#auto-bar label.auto-file{padding:7px 9px;margin:0;border:1px solid #d7d9ed;border-radius:8px;cursor:pointer;background:white;color:#392f92;font:bold 12px/1.3 system-ui}
 #auto-bar #auto-stop{color:#a42424} #auto-bar .rec{background:#a42424;color:white}
 #auto-state,#auto-text{display:block;font-size:12px;line-height:1.45;overflow-wrap:anywhere;margin:5px 0}
 #auto-bar summary{cursor:pointer;color:#403699;font-size:12px;margin:6px 0}
 #auto-dialog{background:white;border:1px solid #dce1ed;border-radius:18px;padding:22px;width:min(510px,94vw);max-height:92dvh;overflow:auto;box-shadow:0 12px 64px #16204530;margin:auto}
 #auto-dialog::backdrop{background:#151e3b66}
 #auto-form{display:block;box-shadow:none;padding:0;border:0}
 #auto-form input{flex:none}
 #auto-form button{display:inline-block;width:auto;font-size:14px;padding:8px 14px}
 #auto-dialog h2{margin:0 0 6px;font-size:21px}
 #auto-dialog label{display:flex;align-items:center;gap:8px;margin:10px 0;font:600 14px/1.4 system-ui}
 #auto-dialog input[type=checkbox]{width:18px;height:18px;min-height:0;margin:0;accent-color:#5140cb}
 #auto-dialog .fields{display:grid;grid-template-columns:1fr 1fr;gap:3px 14px}
 #auto-dialog .fields label{display:block;font-size:12px;margin:5px 0}
 #auto-dialog input[type=number]{display:block;border:1px solid #c9cce0;border-radius:8px;color:#192642;font:16px system-ui;width:100%;margin-top:3px;padding:8px}
 #auto-dialog p{color:#545e74;font-size:13px;margin:9px 0}
 #auto-dialog #auto-warning{color:#a42424}
 `;
 document.head.append(style);
 const bar=document.createElement('section');bar.id='auto-bar';
 bar.innerHTML=`<div class="auto-row"><button type="button" id="auto-open">Nadaj uprawnienia</button><button type="button" id="auto-stop" hidden>Wyłącz autonomię</button></div>
 <span id="auto-state">Tryb ręczny · zatwierdzasz każdy plan</span>
 <div id="auto-audio" hidden>
 <div class="auto-row"><button id="auto-demo-office">ODS + PDF</button>`+
 (desktop?'<button id="auto-demo-audit">Suma + OCR</button>':'<button id="auto-demo-mixed">DOCX + XLSX</button>')+
 `<button id="auto-demo-total">Suma</button><button id="auto-demo-deny">Odmowa</button></div>
 <div class="auto-row" style="margin-top:6px"><label for="auto-wav" class="auto-file">Wczytaj WAV<input id="auto-wav" type="file" accept=".wav,audio/wav" hidden></label>`+
 (desktop?'':'<button id="auto-mic">Nagraj polecenie</button>')+`</div>
 <details><summary>Próbki i polecenia głosowe</summary><div id="auto-phrases"></div></details><div id="auto-text"></div></div>
 <details id="auto-history" hidden><summary>Dziennik sesji</summary><ol style="font-size:12px;padding-left:18px" id="auto-log"></ol><button id="auto-export">Pobierz dziennik</button></details>`;
 $('r-status').before(bar);
 const dialog=document.createElement('dialog');dialog.id='auto-dialog';document.body.append(dialog);
 dialog.innerHTML=`<form id="auto-form">
 <h2>Autonomia w tej sesji</h2>
 <p>Po włączeniu każde zlecone zadanie w podanym zakresie wykona się bez pytania. Dozwolone jest liczenie sumy. `+
 (desktop?'Każde zadanie zapisze dane terminala, nagranie WAV i ZIP na pulpicie.':'Wyniki są gotowe do pobrania. Edytor pozostanie bez zmian.')+`</p>
 <label><input id="auto-files" type="checkbox">`+(desktop?'Twórz ODS, ODT oraz PDF':'Twórz dokumenty i arkusze (ODT, ODS, PDF, DOCX, XLSX)')+`</label>`+
 (desktop?'<label><input type="checkbox" id="auto-ocr">Uruchamiaj Chromium i OCR, zapisuj obraz PNG</label><p>Zaznaczenie obu opcji udostępnia też pełny raport.</p>':'')+`
 <label><input type="checkbox" id="auto-voice">Wykonuj rozpoznane polecenia głosowe</label>
 <div class="fields">
 <label>Limit zadań<input type="number" id="auto-limit" required min="1" max="50" value="6"></label>
 <label>Ważność w minutach<input type="number" id="auto-time" required min="1" max="60" value="30"></label>
 <label>Wiersze na zadanie<input id="auto-rows" type="number" required min="1" max="500" value="100"></label>
 <label>Suma na zadanie w PLN<input id="auto-max" type="number" required min="0" max="49999999995" step="0.01" value="5000"></label>
 </div>
 <p>Głos może zostać błędnie rozpoznany. Używaj zaufanych nagrań. Każdy z dostępem do tej sesji może skorzystać z uprawnień. Wyłączenie zatrzymuje kolejne operacje, bez cofania rozpoczętej pracy.</p>
 <p id="auto-warning" role="alert"></p>
 <div class="auto-row"><button type="submit" class="primary" id="auto-grant">Włącz autonomię</button><button type="button" id="auto-cancel">Anuluj</button></div></form>`;
 let busy=false,rec=null,micStream=null,watchdog,log=[],generation=0;
 function record(entry){
    const row={time:new Date().toISOString(),...entry};
    log=[...log.slice(-49),row];
    const li=document.createElement('li');
    li.textContent=new Date(row.time).toLocaleTimeString('pl-PL')+' · '+row.event+' · '+row.detail;
    $('auto-history').hidden=false;
    const list=$('auto-log');list.prepend(li);if(list.children.length>8)list.lastChild.remove();
 }
 $('auto-export').onclick=()=>{
    const a=document.createElement('a');a.download='PageVM-sesja.json';
    const url=URL.createObjectURL(new Blob([JSON.stringify(log,null,2)],{type:'application/json'}));
    a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),10000);
 };
 const sync=()=>{
   const state=session.info();
   $('auto-open').hidden=!!state;$('auto-stop').hidden=!state;
   $('auto-audio').hidden=!state?.policy.voice;
   $('auto-stop').disabled=false;
   $('r-plan').textContent=state?'Wykonaj':'Pokaż plan';
   if(desktop)$('job').hidden=!!state;
   $('auto-state').textContent=state?(state.expired?'Uprawnienia wygasły':!state.remaining?'Limit wyczerpany':
     'Auto · '+state.remaining+' z '+state.policy.maxRuns+' zadań do '+new Date(state.expiresAt).toLocaleTimeString('pl-PL',{hour:'2-digit',minute:'2-digit'})+(state.policy.voice?' · próbki WAV':'')):
      'Tryb ręczny · zatwierdzasz każdy plan';
 };
 const update=(s,k,speech)=>{
    if(speech){$('r-input').value=speech.command;$('auto-text').textContent='„'+speech.transcript+'” · '+Math.round(speech.ms)+' ms'}
    notify(s,k);
 };
 $('auto-open').onclick=()=>{
   if(busy||working())return;
   $('auto-form').reset();$('auto-warning').textContent='';dialog.showModal();
 };
 $('auto-cancel').onclick=()=>dialog.close();
 $('auto-form').onsubmit=async e=>{
   e.preventDefault();
   if(busy||working())return;
   busy=true;$('auto-grant').disabled=true;
   try{
     const options={files:$('auto-files').checked,voice:$('auto-voice').checked,ocr:!!$('auto-ocr')?.checked,
       maxRows:$('auto-rows').valueAsNumber,maxRuns:$('auto-limit').valueAsNumber,
       maxCents:Math.round($('auto-max').valueAsNumber*100),ttlSec:$('auto-time').valueAsNumber*60};
     const state=await session.allow(options);
     generation++;reset();sync();dialog.close();
     record({event:'Uprawnienia',detail:state.policy.ops.join(' · '),...state});
     notify('Autonomia włączona. Wpisz polecenie'+(options.voice?' lub wybierz próbkę WAV.':'.'),'enabled');
     if(options.voice){
        $('auto-phrases').textContent='';
        fetch(new URL('grammar.json',base)).then(r=>r.json()).then(data=>{
          for(const [text,dsl] of Object.entries(data.dsl)){
            const line=document.createElement('p');line.style.fontSize='12px';
            line.textContent=text+' → '+dsl.join(' + ');$('auto-phrases').append(line);
          }
        }).catch(()=>{});
     }
   }catch(e){$('auto-warning').textContent=e.message}
   finally{busy=false;$('auto-grant').disabled=false}
 };
 function stopMic(){
    clearTimeout(watchdog);
    if(rec&&rec.state==='recording')rec.stop();
    micStream?.getTracks().forEach(t=>t.stop());micStream=null;rec=null;
    if($('auto-mic'))$('auto-mic').textContent='Nagraj polecenie';
 }
 async function stop(){
   generation++;stopMic();const result=session.revoke();
   sync();$('auto-text').textContent='';reset();record({event:'Wyłączono',detail:'Koniec uprawnień'});
   notify('Tryb ręczny. Rozpoczęte zadanie może się jeszcze zakończyć.','idle');
   try{await result}catch{notify('Wyłączono lokalnie. Sprawdź sesję pulpitu.','failed')}
 }
 $('auto-stop').onclick=stop;
 window.addEventListener('pagehide',()=>{if(session.info())stop()});
 setInterval(()=>{if(session.info()?.expired){if(rec){generation++;stopMic()}sync()}},3000);
 async function submit(value=null){
    if(busy||working()||rec)return;
    const from=value?'voice':'text',version=generation;
    busy=true;reset();lock(true);sync();notify('Sprawdzam zlecenie…','running');
    try{
       const start=performance.now();
       const blob=typeof value==='string'?await fetch(new URL('demo-'+value+'.wav',base)).then(r=>{if(!r.ok)throw Error('Brak próbki');return r.blob()}):value;
       if(version!==generation)throw Error('Sesja odwołana.');
       const info=await session.run({text:$('r-input').value,blob,read,notify:update,
          decode:async(b,r)=>{
            const voice=await import('./speech.mjs');
            try{return await voice.recognize(b,r)}
            finally{if(!desktop)await voice.releaseVoice()}
          },execute});
       record({event:'Zweryfikowano',source:from,detail:info.dsl.join(' → '),amountCents:info.amountCents,
          requestId:info.autonomy.requestId,remaining:info.autonomy.remaining,rowsSHA256:info.rowsSHA256,
          totalMs:Math.round(performance.now()-start),speechMs:info.autonomy.speech?.ms,planMs:info.planningMs});
    }catch(e){
       record({event:'Zatrzymano',source:from,detail:e.message});
       notify(e.message,'failed');
    }finally{busy=false;lock(false);sync()}
 }
 for(const name of ['office','audit','mixed','total','deny']){
    const b=$('auto-demo-'+name);if(b)b.onclick=()=>submit(name);
 }
 $('auto-wav').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)submit(f)};
 if(!desktop)$('auto-mic').onclick=async()=>{
    if(rec){stopMic();return}
    if(busy||working()||!session.info()?.policy.voice)return;
    const current=session.info();
    if(current.expired||!current.remaining){notify('Brak aktywnego limitu nagrań.','failed');return}
    const version=generation;let chunks=[];
    busy=true;
    try{
       if(!navigator.mediaDevices?.getUserMedia||!globalThis.MediaRecorder)throw Error('Brak obsługi mikrofonu. Wczytaj WAV.');
       micStream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1},video:false});
       if(version!==generation||session.info()?.expired){stopMic();return}
       rec=new MediaRecorder(micStream);
       rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
       rec.onstop=()=>{if(version===generation&&chunks.length)submit(new Blob(chunks,{type:chunks[0].type}))};
       rec.start();$('auto-mic').textContent='Zakończ nagranie';
       notify('Nagrywam do 18 s. Zakończ po słowie „koniec”.','recording');
       watchdog=setTimeout(stopMic,18000);
    }catch(e){stopMic();notify(e.message,'failed')}finally{busy=false}
 };
 sync();
 return {enabled:()=>!!session.info(),submit};
}
