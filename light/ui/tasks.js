(()=>{
 const secret=conf.taskKey; delete conf.taskKey;
 if(!secret)return;
 const root=document.createElement('section');
 root.className='section';root.style.overflowWrap='anywhere';
 root.innerHTML='<h3>Wykonawca zadań</h3><p id="phase" role="status">Gotowy do pracy.</p><div class="row"><button id="job" class="primary">Uruchom zadanie</button></div><p id="jobInfo">Arkusz → PTY → OCR → Calc → Writer → WAV</p>';
 $('side').prepend(root);
 const names={input:'Sprawdzam dane',voice:'Rozpoznaję nagranie',pty:'Sprawdzam sumę w terminalu',web:'Obsługuję Chromium i odczytuję kwotę',uno:'Tworzę arkusz i raport w LibreOffice',tts:'Nagrywam wynik',verify:'Weryfikuję pliki'};
 const headers={'X-PageVM-Task':secret,'Content-Type':'application/json'};
 const box=document.createElement('section');
 box.className='section';
 box.innerHTML='<div class="over">LOKALNY MODEL ONNX</div><h3>Zleć zadanie</h3><textarea id="r-input" rows="2" maxlength="480" aria-label="Polecenie dla wykonawcy" style="resize:vertical;min-height:64px;height:68px;font:inherit;width:100%;margin-bottom:8px">Zapisz arkusz ODS, potem utwórz dokument PDF</textarea><div class="row"><button id="r-plan" class="primary">Pokaż plan</button><button id="r-total">Suma</button><button id="r-ocr">OCR</button></div><p id="r-status" role="status" style="overflow-wrap:anywhere">Użyję bieżącego arkusza.</p>';
 $('side').prepend(box);
 const msg=(s,kind)=>{const a=$('r-status');a.textContent=s;a.dataset.kind=kind};
 const current=()=>parseCSV(state.csv).rows;
 let active=false;
 const protect=b=>{active=b;for(const k of ['r-input','r-total','r-ocr','r-plan'])$(k).disabled=b};
 const end=e=>{msg(e.message||'Błąd wykonawcy.','failed');protect(false)};
 $('r-total').onclick=()=>{$('r-input').value='Podlicz kwoty'};
 $('r-ocr').onclick=()=>{$('r-input').value='Sprawdź sumę przez OCR'};
 async function deliver({p,rows,meta,grantId},api){
       const requestId=meta?.requestId||api.requestID();
       const response=await fetch('/task/start',{method:'POST',headers,body:JSON.stringify({rows,dsl:p.dsl,voice:false,requestId,...(meta?{grantId,source:meta.source}:{})})});
       if(!response.ok)throw Error(response.status===409?'Inne zadanie jest w toku.':'Nie przyjęto planu.');
       const {job,workflow,requestId:accepted}=await response.json();
       if(accepted!==requestId||workflow!==p.workflow||job!=='pagevm-router-'+requestId)throw Error('Niezgodne potwierdzenie pulpitu.');
       const since=performance.now();
       while(performance.now()-since<1200000){
          await new Promise(resolve=>setTimeout(resolve,1300));
          const stateResponse=await fetch('/task/state?requestId='+requestId,{headers,cache:'no-store'});
          if(!stateResponse.ok)throw Error('Brak stanu zadania. Sprawdź Downloads.');
          const status=await stateResponse.json();
          if(status.status==='running'){msg(names[status.stage]||'Sprawdzam wynik…','running');continue}
          if(status.status==='failed')throw Error('Zatrzymano na etapie '+status.stage);
          await api.verifyDesktop(p,requestId,job,status);
          msg('Zweryfikowano • '+money(p.amountCents)+' • '+Math.round(status.ms/1000)+' s • '+p.dsl.join(' → '),'verified');
          box.dataset.receipt=JSON.stringify({plan:p,status,...(meta?{autonomy:meta}:{})});
          return {...p,autonomy:meta};
       }
       throw Error('Upłynął czas podglądu. Sprawdź stan przed ponowieniem.');
 }
 async function remote(action,data,token){
    const audio=action==='listen';
    const response=await fetch('/task/'+action,{method:'POST',
       headers:audio?{...headers,'Content-Type':'audio/wav','X-PageVM-Grant':token}:headers,
       body:audio?data:JSON.stringify(data),keepalive:action==='revoke'});
    if(!response.ok)throw Error(({403:'Brak aktywnych uprawnień.',409:'Wykonawca zajęty.',422:'Nie rozpoznano dozwolonego polecenia.',503:'Brak dekodera mowy.'})[response.status]||'Sprawdź zakres lub nagranie.');
    return response.json();
 }
 let auto;
 Promise.all([import('/slm/session.mjs'),import('/slm/router.mjs')]).then(([module,api])=>{
   auto=module.setup({engine:'desktop',read:current,notify:msg,remote,working:()=>active,reset:()=>{},
     lock:b=>{protect(b);box.querySelectorAll('#auto-bar input,#auto-bar button:not(#auto-stop)').forEach(el=>el.disabled=b)},
     execute:opts=>{opts.check();return deliver(opts,api)}
   });
 }).catch(e=>msg('Nie załadowano uprawnień. '+e.message,'failed'));
 $('r-plan').onclick=async()=>{
   if(auto?.enabled())return auto.submit();
   if(active)return;
   protect(true);
   try{
    const cmd=$('r-input').value;
    msg('Uruchamiam lokalny model…','loading');
    const api=await import('/slm/router.mjs');
    const p=await api.plan(cmd,current(),'desktop');
    msg('Plan gotowy. Czekam na decyzję.','planned');
    modal('Sprawdź plan','<p id="r-command"></p><pre id="r-dsl" style="white-space:pre-wrap;padding:14px;background:#eef0fb;border-radius:10px"></pre><p id="r-effects"></p><p id="r-metric"></p><button id="r-run" class="primary">Zatwierdź i wykonaj</button>');
    $('r-command').textContent=cmd;
    $('r-dsl').textContent=p.dsl.join('\n')+'\nVERIFY '+money(p.amountCents);
    $('r-effects').textContent=p.count+' poz. • '+p.effects+'. W Downloads powstanie prywatne archiwum ZIP.';
    $('r-metric').textContent='ONNX · '+p.planningMs+' ms · '+p.workflow;
    $('dialog').addEventListener('close',()=>{if(!active)msg('Anulowano plan.','idle')},{once:true});
    protect(false);
    $('r-run').onclick=async()=>{
      if(active)return;
      protect(true);dismiss();
      try{
       msg('Sprawdzam plan i dane…','running');
       const rows=current();
       await api.verifyPlan(p,$('r-input').value,rows,'desktop');
       await deliver({p,rows},api);
       protect(false);
      }catch(e){end(e)}
    };
   }catch(e){end(e)}
 };
 async function watch(){
   try{
     const r=await fetch('/task/state',{headers,cache:'no-store'});if(!r.ok)throw Error();
     const t=await r.json();
     $('job').disabled=t.status==='running';
     if(t.status==='running')$('phase').textContent=names[t.stage]||'Pracuję…';
     else if(t.status==='ok')$('phase').textContent=(t.source==='sample'?'Przykład':'Wynik')+' • '+money(t.amountCents)+' • '+Math.round(t.ms/1000)+' s';
     else if(t.status==='failed')$('phase').textContent='Zatrzymano na etapie '+t.stage+'. Sprawdź dziennik.';
     else $('phase').textContent='Gotowy do pracy.';
     if(t.job)$('jobInfo').textContent=t.status==='ok'?'Zapisano '+t.job+'.zip w Downloads. Użyj sh Tiger.sh odbierz.':'Etapy • '+(t.finished||[]).join(' → ');
   }catch{$('phase').textContent='Oczekiwanie na połączenie…'}
   setTimeout(watch,2100);
 }
 $('job').onclick=()=>{
  modal('Raport w kilku aplikacjach','<p>Wykonawca przetworzy bieżący arkusz w terminalu i przeglądarce, odczyta obraz przez OCR, sprawdzi sumę w Calc, utworzy dokument Writer, PDF i polski WAV. Zapisze pliki na prywatnym woluminie.</p><p><label><input id="audioGate" type="checkbox" checked> Najpierw rozpoznaj próbkę „uruchom raport” z paczki</label></p><button class="primary" id="startJob">Zatwierdź i rozpocznij</button>');
  $('startJob').onclick=async()=>{
    const voice=$('audioGate').checked;dismiss();$('job').disabled=true;
    try{const r=await fetch('/task/start',{method:'POST',headers,body:JSON.stringify({voice,rows:parseCSV(state.csv).rows})});
     if(!r.ok)throw Error();good('Zadanie przekazane. Zachowaj otwarte aplikacje bez zmian.');
    }catch{good('Nie rozpoczęto zadania. Sprawdź format danych i stan wykonawcy.',true)}
  };
 };
 watch();
})();
