import {setup} from './session.mjs';
import {plan,verifyPlan,readCSV,digest} from './router.mjs';
const $=id=>document.getElementById(id);
const fmt=n=>(n/100).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+' zł';
const examples=['Podlicz kwoty','Zapisz arkusz ODS, potem utwórz dokument PDF','Utwórz dokument DOCX','Zapisz tabelę jako XLSX'];
const elapsed=t=>Math.round((performance.now()-t)*100)/100;
let preview,running=false,revision=0,urls=[];
const drawer=$('assistant');
function notice(text,mode='idle'){
  $('r-status').textContent=text;
  $('r-status').dataset.kind=mode;
}
function reset(){
  if(running)return;
  revision++;
  preview=null;
  $('r-review').hidden=true;
  notice(auto?.enabled()?'Sesja autonomiczna · sprawdzę uprawnienia przed startem.':'Najpierw sprawdź wygenerowany plan.');
}
const archive=document.createElement('details');
archive.id='auto-archive';archive.hidden=true;
const heading=document.createElement('summary');archive.append(heading);$('r-files').after(archive);
const previous=[];
function cleared(){
  const files=$('r-files');
  if(urls.length){
    const row=document.createElement('div');
    row.className='archived-result';
    row.append(...files.childNodes);
    const caption=row.querySelector('small');
    if(caption)caption.textContent=caption.textContent.replace('Ostatni poprawny wynik','Wynik');
    previous.unshift({urls,row});
    heading.after(row);
    while(previous.length>8){
      const old=previous.pop();
      old.row.remove();for(const url of old.urls)URL.revokeObjectURL(url);
    }
    archive.hidden=false;
    heading.textContent='Poprzednie wyniki w tej karcie ('+previous.length+'/8)';
  }
  urls=[];files.replaceChildren();delete drawer.dataset.receipt;
}
function lock(flag){
  running=flag;
  drawer.querySelectorAll('button:not(#r-close),input,textarea').forEach(el=>el.disabled=flag);
  $('r-file-btn').setAttribute('aria-disabled',String(flag));
}
function addFile(blob,name,title){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);urls.push(a.href);
  a.download=name;a.textContent=title;
  $('r-files').append(a);
}
function input(){return readCSV($('r-csv').value)}
function openPanel(visible){
  drawer.hidden=!visible;
  $('r-toggle').setAttribute('aria-expanded',String(visible));
  if(visible)$('r-input').focus();
  else $('r-toggle').focus();
}
$('r-toggle').onclick=()=>openPanel(drawer.hidden);
$('r-close').onclick=()=>openPanel(false);
drawer.addEventListener('keydown',e=>{if(e.key==='Escape')openPanel(false);e.stopPropagation()});
$('r-input').oninput=reset;$('r-csv').oninput=reset;
$('r-file').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';if(!file||running)return;
  reset();
  try{
    if(file.size>160000)throw Error('Za duży plik CSV.');
    const saved=revision;
    const content=await file.text();const rows=readCSV(content);
    if(saved!==revision||running)return;
    $('r-csv').value=content;
    notice('Wczytano '+rows.length+' poz. do wykonawcy.');
  }catch(err){notice(err.message,'failed')}
};
['Suma','Arkusz + PDF','DOCX','XLSX'].forEach((label,i)=>{
   const b=document.createElement('button');b.type='button';b.textContent=label;
   b.onclick=()=>{$('r-input').value=examples[i];reset()};
   $('r-choices').append(b);
});
async function deliver({p,rows,meta,check=()=>{}}){
    const started=performance.now(),artifacts=[],completed=[];
    // Validate the full plan before touching UNO. Preserve prior outputs on any failure.
    if(p.dsl.some(step=>step!=='TOTAL SHOW')&&(!window.pagevmOffice||$('actions').hidden))
      throw Error('Najpierw uruchom biuro. Zamknij panel, zainstaluj silnik i wróć do zadania.');
    for(const step of p.dsl){
       check();
       const begin=performance.now();
       notice('Wykonuję '+step+'…','running');
       if(step==='TOTAL SHOW'){
          const check=rows.reduce((n,x)=>n+BigInt(x[1]),0n);
          if(check!==BigInt(p.amountCents))throw Error('Niezgodna suma.');
          completed.push({step,ms:elapsed(begin),verified:true,method:'BigInt'});
          continue;
       }
       const [kind,format]=step.toLowerCase().split(' ');
       const output=await window.pagevmOffice.run({kind,format,rows,totalCents:p.amountCents});
       if(!output.ok||!output.readBack||output.amountCents!==p.amountCents||output.rows!==rows.length||
          output.kind!==kind||output.format!==format||output.bytes.length<100)throw Error('Błąd kontroli pliku.');
       const name='PageVM-'+kind+'.'+format;
       artifacts.push([new Blob([output.bytes],{type:output.mime}),name,kind+' · '+format.toUpperCase()+' ↓']);
       completed.push({step,name,bytes:output.bytes.length,sha256:await digest(output.bytes),
           ms:elapsed(begin),formula:output.formula||null,verified:true,readBack:output.verifiedAs,pdfHeader:output.pdfHeader});
    }
    check();
    const receipt={...p,...(meta?{autonomy:meta}:{}),verified:true,completed,executeAndVerifyMs:elapsed(started)};
    cleared();
    const caption=document.createElement('small');
    caption.style.width='100%';
    caption.textContent='Ostatni poprawny wynik · '+p.count+' poz. · '+fmt(p.amountCents)+' · '+p.rowsSHA256.slice(0,8);
    $('r-files').append(caption);
    for(const params of artifacts)addFile(...params);
    addFile(new Blob([JSON.stringify(receipt,null,2)],{type:'application/json'}),'PageVM-wynik.json','Dziennik JSON ↓');
    drawer.dataset.receipt=JSON.stringify(receipt);
    notice('Zweryfikowano '+fmt(p.amountCents)+' · '+receipt.executeAndVerifyMs+' ms','verified');
    $('r-files').scrollIntoView({block:'nearest'});
    return receipt;
}
const auto=setup({engine:'local',read:input,notify:notice,execute:deliver,working:()=>running,lock,reset});
$('r-plan').onclick=async()=>{
 if(auto.enabled())return auto.submit();
 if(running)return;
 reset();lock(true);notice('Tworzę plan na urządzeniu…','running');
 try{
   const p=await plan($('r-input').value,input(),'local');
   preview=p;
   $('r-dsl').textContent=p.dsl.join('\n')+'\nVERIFY '+p.count+' × PLN · '+fmt(p.amountCents);
   $('r-meta').textContent='ONNX · '+p.planningMs+' ms · '+p.description;
   $('r-review').hidden=false;
   notice('Plan gotowy. Potwierdź, aby rozpocząć.','planned');
   $('r-run').scrollIntoView({block:'nearest'});
 }catch(e){notice(e.message,'failed')}
 finally{lock(false)}
};
$('r-run').onclick=async()=>{
 if(running||!preview)return;
 lock(true);
 const p=preview;preview=null;$('r-review').hidden=true;
 try{
    const rows=input();
    await verifyPlan(p,$('r-input').value,rows,'local');
    await deliver({p,rows});
 }catch(e){notice(e.message,'failed')}
 finally{lock(false)}
};
if(new URL(location.href).searchParams.has('assistant'))openPanel(true);
