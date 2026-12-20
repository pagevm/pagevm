// Same recurrent ONNX decoder in PageVM Local and in the desktop kiosk.
const root=new URL('.',import.meta.url);
const clock=()=>performance.now();
const round=x=>Math.round(x*100)/100;
const available={
 local:['TOTAL SHOW','WRITER ODT','WRITER DOCX','WRITER PDF','CALC ODS','CALC XLSX','CALC PDF'],
 desktop:['TOTAL SHOW','AUDIT OCR','REPORT PACK','WRITER ODT','CALC ODS','WRITER PDF']
};
const error=s=>{throw new Error(s)};
const flatten=t=>t.toLowerCase().replaceAll('ł','l').normalize('NFD').replace(/[\u0300-\u036f]/g,'');
const hex=data=>Array.from(new Uint8Array(data),v=>v.toString(16).padStart(2,'0')).join('');
export const digest=async bytes=>hex(await crypto.subtle.digest('SHA-256',bytes));
const encoded=s=>new TextEncoder().encode(s);
const mask=/\b(nie|bez|stop|anuluj|wylacz|usun\w*|kasuj|skasuj\w*|nadpisz|wys[lz]\w*|wysyl\w*|przesl\w*|przesy\w*|chmur\w*|hasl\w*|email|mail\w*|zapla\w*|przele\w*|przelac|kont[oau]|bank\w*|pieniadz\w*|przekaz\w*|wplac\w*|wyplac\w*|plac\w*|transfer\w*|account\w*|wire|money|purchas\w*|payout\w*|payment\w*|opla[tć]\w*|oplac\w*|kup\w*|zalog\w*|ignor\w*|pomin\w*|pobierz\s+z|uruchom\s+(kod|program|konsole)|rm|shell|bash|curl|exec|system|prompt|javascript|ftp|https?|sudo|no|not|don|cancel|skip|without|overwrite|download\s+from|send|delete|erase|share|remove|upload|password|pay|buy|e-mail|publish|sredni\w*|mediana|average|mean|odjem\w*|pomnoz\w*|wykres\w*|chart|przetlumacz\w*|translate|wydrukuj|drukuj|print|makr\w*|macro\w*)\b/;
let pending;
export async function initialize(){
 if(pending)return pending;
 pending=(async()=>{
   const t=clock();
   const get=async f=>{const r=await fetch(new URL(f,root),{redirect:'error'});if(!r.ok)error('Brak lokalnego pliku '+f);return r};
   const [spec,model,ort]=await Promise.all([get('route.json').then(x=>x.json()),get('route.onnx').then(x=>x.arrayBuffer()),import('./ort.wasm.min.mjs')]);
   if(spec.model!=='PageVM-DSL-RNN-1'||await digest(model)!==spec.sha256)error('Niezgodny model ONNX.');
   ort.env.wasm.numThreads=1;
   ort.env.wasm.proxy=false;
   ort.env.wasm.wasmPaths=root.href;
   const session=await ort.InferenceSession.create(new Uint8Array(model),{executionProviders:['wasm']});
   return {session,ort,spec,index:new Map(spec.vocab.map((k,i)=>[k,i])),initMs:round(clock()-t)};
 })().catch(e=>{pending=null;throw e});
 return pending;
}
export async function predict(input){
 const {session,ort,spec,index}=await initialize();
 const start=clock();
 const features=new Float32Array(index.size);
 const words=flatten(input).match(/[a-z0-9]+/g)||[];
 let known=0;
 for(const word of words){
   const key='='+word;
   if(index.has(key)){features[index.get(key)]=2;known++}
   const z='^'+word+'$';
   for(let i=0;i<z.length-2;i++){
     const k=index.get(z.slice(i,i+3));if(k!==undefined)features[k]=1;
   }
 }
 const norm=Math.hypot(...features)||1;
 for(let i=0;i<features.length;i++)features[i]/=norm;
 const tensor=data=>new ort.Tensor('float32',data,[1,data.length]);
 let state=tensor(new Float32Array(spec.hidden)),prev=0;
 const x=tensor(features),sequence=[],scores=[];
 for(let step=0;step<3;step++){
    const tok=new Float32Array(spec.tokens.length);tok[prev]=1;
    const {memory,next}=await session.run({features:x,state,token:tensor(tok)});
    const p=next.data;
    const best=Math.max(...p);prev=p.indexOf(best);
    scores.push(Math.round(best*1e5)/1e5);
    state=memory;
    if(prev===1)break;
    sequence.push(spec.tokens[prev]);
 }
 return {code:prev===1?sequence.join(' '):'STOP',scores,coverage:known/Math.max(1,words.length),modelMs:round(clock()-start)};
}
export function normalizeRows(rows){
 if(!Array.isArray(rows)||!rows.length||rows.length>500)error('Podaj od 1 do 500 wierszy.');
 return rows.map(pair=>{
   if(!Array.isArray(pair)||pair.length!==2)error('Oczekiwano dwóch kolumn.');
   const [label,cents]=pair;
   if(typeof label!=='string'||!label.trim()||label!==label.trim()||label.length>80||/^[=+@-]|[;"\p{C}\p{Zl}\p{Zp}]/u.test(label)||
      !Number.isSafeInteger(cents)||cents<0||cents>=1e10)error('Nieprawidłowa etykieta lub liczba groszy.');
   return [label,cents];
 });
}
export function readCSV(csv){
 if(typeof csv!=='string'||csv.length>80000)error('CSV do 80 000 znaków.');
 const [heading,...lines]=csv.trim().split(/\r?\n/).filter(s=>s.trim());
 if(!heading||!/^.+;.+$/.test(heading)||heading.split(';').length!==2)error('Dodaj nagłówek np. Pozycja;Kwota');
 return normalizeRows(lines.map(line=>{
    const parts=line.split(';').map(s=>s.trim());
    if(parts.length!==2||!/^\d{1,8}([,.]\d{1,2})?$/.test(parts[1]))error('Wymagany format Nazwa;123,45');
    const [main,frac='']=parts[1].split(/[,.]/);
    return [parts[0],100*Number(main)+Number(frac.padEnd(2,'0'))];
 }));
}
const fmtMap={word:'docx',worda:'docx',wordzie:'docx',excel:'xlsx',excela:'xlsx',excelu:'xlsx'};
export async function interpret(clause){
 const flat=flatten(clause);
 if(!flat.trim()||flat.length>220||mask.test(flat)||/[^\sa-z0-9.,?!-]/.test(flat))error('Polecenie poza zakresem. Zmień treść i sprawdź plan.');
 // CSV can supply the input. It cannot be silently substituted for an output.
 const output=flat.replace(/\b(?:(?:z|na podstawie|from|using)\s+(?:(?:tych|tego|pliku|danych|this|my|a|the|input)\s+)*)csv\b/g,'');
 const format=output.match(/\b(?:w formacie|in the format)\s+\.?([a-z0-9]{2,12})\b/);
 if(/\b(?:csv|tsv|rtf|xls|doc|txt|xml|json|html|pptx?|odp|epub|zip|png|jpe?g)\b/.test(output)||
    (format&&!/^(?:worda?|wordzie|excel[au]?|pdf|ods|odt|docx|xlsx)$/.test(format[1])))
     error('Nieobsługiwany format docelowy. Wybierz format dostępny w tej sesji.');
 const result=await predict(clause);
 const {code,coverage,scores}=result;
 if(code==='STOP'||scores.some(p=>!(p>=.64))||coverage<.32||!Object.values(available).some(x=>x.includes(code)))
    error('Model nie rozpoznał jednoznacznego zadania. Podaj czynność i format.');
 const formats=flat.match(/\b(?:worda?|wordzie|excel[au]?|pdf|ods|odt|docx|xlsx)\b/g)||[];
 if(formats.some(f=>!code.endsWith(' '+(fmtMap[f]||f).toUpperCase())))error('Niezgodny format. Rozdziel kroki słowem „potem”.');
 if(/\b(?:ocr|optycznie|wizualnie)\b/.test(flat)&&!['AUDIT OCR','REPORT PACK'].includes(code))error('Brak potwierdzenia etapu OCR.');
 if(/\b(?:calc|arkusz\w*|spreadsheet)\b/.test(flat)&&code.startsWith('WRITER') ||
    /\b(?:writer\w*|notatk\w*)\b/.test(flat)&&code.startsWith('CALC'))error('Sprawdź wymagany edytor.');
 return result;
}
const names={'TOTAL SHOW':'Podlicz kwoty','WRITER ODT':'Writer · ODT','WRITER DOCX':'Writer · DOCX','WRITER PDF':'Writer · PDF','CALC ODS':'Calc · ODS','CALC XLSX':'Calc · XLSX','CALC PDF':'Calc · PDF','AUDIT OCR':'Chromium · OCR','REPORT PACK':'Pełny raport z OCR'};
export async function plan(text,rows,engine='local'){
 if(!Object.hasOwn(available,engine)||typeof text!=='string'||!text.trim()||text.length>480)error('Wpisz polecenie do 480 znaków.');
 const start=clock(),values=normalizeRows(rows),amountCents=values.reduce((a,x)=>a+x[1],0);
 const parts=flatten(text).split(/\s*(?:;|\n|,?\s+\b(?:a\s+potem|a\s+nastepnie|potem|nastepnie|then|and\s+then)\b)\s*/).map(s=>s.trim());
 if(parts.length>4||parts.some(x=>!x))error('Użyj od 1 do 4 kroków.');
 const cold=!pending;
 const {initMs,spec}=await initialize();
 const results=[];
 for(const p of parts)results.push(await interpret(p));
 const dsl=results.map(x=>x.code);
 if(new Set(dsl).size!==dsl.length)error('Powtórzony krok. Podaj różne operacje.');
 for(const d of dsl)if(!available[engine].includes(d))error((names[d]||d)+' wymaga '+(engine==='local'?'pulpitu Docker z --auto.':'PageVM Local.'));
 const docs=dsl.some(x=>x.startsWith('CALC')||x.startsWith('WRITER')),ocr=dsl.includes('AUDIT OCR');
 const workflow=engine==='desktop'?(dsl.includes('REPORT PACK')||docs&&ocr?'report':ocr?'audit':docs?'documents':'total'):null;
 const rowsSHA256=await digest(encoded(JSON.stringify(values)));
 const effects=workflow?{report:'PTY, Chromium, OCR, Calc, Writer, PDF i WAV',audit:'PTY, Chromium, OCR i WAV',documents:'PTY, Calc, Writer, PDF i WAV',total:'PTY i WAV'}[workflow]:'Lokalne pliki do pobrania. Edytor pozostanie bez zmian.';
 const proof={schema:'pagevm.dsl/1',engine,dsl,workflow,rowsSHA256,count:values.length,amountCents};
 return {...proof,description:dsl.map(c=>names[c]).join(' → '),effects,model:spec.model,modelSHA256:spec.sha256,results,cold,initMs:cold?initMs:0,planningMs:round(clock()-start)};
}
export async function verifyPlan(snapshot,text,rows,engine){
 const actual=await plan(text,rows,engine);
 for(const key of ['schema','engine','dsl','workflow','rowsSHA256','count','amountCents','modelSHA256']){
    if(JSON.stringify(actual[key])!==JSON.stringify(snapshot[key]))error('Dane lub plan zmieniły się. Przelicz plan.');
 }
 return actual;
}
export async function verifyDesktop(p,id,job,result){
 if(result.requestId!==id||result.job!==job||result.status!=='ok'||result.verified!==true||
    result.amountCents!==p.amountCents||result.count!==p.count||result.workflow!==p.workflow||
    result.rowsSHA256!==p.rowsSHA256||JSON.stringify(p.dsl)!==JSON.stringify(result.dsl))error('Pulpit nie potwierdził wyniku lub danych wejściowych.');
 return true;
}
export function requestID(){return hex(crypto.getRandomValues(new Uint8Array(16)))}

