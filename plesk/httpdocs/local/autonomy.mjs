// A grant belongs to one open tab. Never put its secret in telemetry, URLs or storage.
import {plan,verifyPlan,requestID} from './router.mjs';
const office=['CALC ODS','WRITER ODT','WRITER PDF'];
const files=[...office,'WRITER DOCX','CALC XLSX','CALC PDF'];
const scopes={total:['TOTAL SHOW'],documents:['TOTAL SHOW',...office],audit:['TOTAL SHOW','AUDIT OCR'],
 report:['TOTAL SHOW',...office,'AUDIT OCR','REPORT PACK']};
const fail=message=>{throw Error(message)};
export function buildGrant(engine,options){
 const {maxRows,maxCents,maxRuns,ttlSec,voice}=options;
 if(!['local','desktop'].includes(engine)||typeof voice!=='boolean')fail('Niepoprawny profil uprawnień.');
 for(const [n,min,max] of [[maxRows,1,500],[maxCents,0,4999999999500],[maxRuns,1,50],[ttlSec,1,3600]]){
   if(!Number.isSafeInteger(n)||n<min||n>max)fail('Sprawdź zakresy w uprawnieniach.');
 }
 let ops=['TOTAL SHOW'];
 if(options.files===true)ops.push(...(engine==='desktop'?office:files));
 if(engine==='desktop'&&options.ocr===true){
    ops.push('AUDIT OCR');
    if(options.files===true)ops.push('REPORT PACK');
 }
 return Object.freeze({ops:Object.freeze(ops),maxRows,maxCents,maxRuns,ttlSec,voice});
}

export function createSession(engine,remote=null,now=()=>Date.now(),ticks=()=>performance.now()){
 let grant=null,serial=0,active=false;
 const valid=g=>{
    if(!g||g!==grant||g.serial!==serial)fail('Brak aktywnych uprawnień.');
    if(now()>=g.expiresAt||ticks()>=g.deadline)fail('Uprawnienia wygasły. Ustaw nową sesję.');
 };
 const info=()=>grant?{policy:grant.policy,remaining:grant.remaining,expiresAt:grant.expiresAt,
    expired:now()>=grant.expiresAt||ticks()>=grant.deadline}:null;
 async function revoke(){
   const g=grant;grant=null;serial++;
   if(remote&&g)await remote('revoke',{grantId:g.id});
 }
 async function allow(options){
   if(active||grant)fail('Najpierw zakończ poprzednią sesję.');
   const policy=buildGrant(engine,options),version=++serial;
   const deadline=ticks()+policy.ttlSec*1000;
   const result=remote?await remote('grant',policy):{grantId:requestID(),expiresAt:now()+policy.ttlSec*1000};
   if(version!==serial){
      if(remote)await remote('revoke',{grantId:result.grantId});
      fail('Sesja odwołana.');
   }
   if(!result.grantId||!Number.isFinite(result.expiresAt))fail('Brak potwierdzenia sesji.');
   grant={id:result.grantId,serial:version,deadline,policy,expiresAt:result.expiresAt,remaining:policy.maxRuns};
   return info();
 }
 async function run({text,blob,read,notify,execute,decode}){
    if(active)fail('Inne zadanie jest w toku.');
    const g=grant;valid(g);
    if(!g.remaining)fail('Limit zadań wyczerpany. Zakończ sesję.');
    if(blob&&!g.policy.voice)fail('Głos wymaga odrębnego uprawnienia.');
    active=true;
    try{
       const rows=read().map(x=>[...x]);
       if(rows.length>g.policy.maxRows)fail('Przekroczono limit wierszy.');
       if(rows.reduce((n,r)=>n+r[1],0)>g.policy.maxCents)fail('Przekroczono limit kwoty.');
       const source=blob?'voice':'text',requestId=requestID();
       let speech=null;
       if(blob){
          notify('Rozpoznaję mowę na urządzeniu…','running');
          speech=await decode(blob,remote?buf=>{valid(g);return remote('listen',buf,g.id)}:null);
          valid(g);
          if(!speech?.command||!speech.transcript)fail('Brak zgodnej komendy głosowej.');
          text=speech.command;
       }
       notify('ONNX · sprawdzam zakres i dane…','running',speech);
       const p=await plan(text,rows,engine);
       valid(g);
       const effects=engine==='desktop'?scopes[p.workflow]:p.dsl;
       if(!effects||![...p.dsl,...effects].every(d=>g.policy.ops.includes(d)))fail('Plan wymaga szerszych uprawnień. Nic nie uruchomiono.');
       if(speech?.dsl&&JSON.stringify(p.dsl)!==JSON.stringify(speech.dsl))fail('Rozpoznana fraza i wynik ONNX są różne.');
       if(p.count>g.policy.maxRows||p.amountCents>g.policy.maxCents)fail('Dane wykraczają poza zakres.');
       await verifyPlan(p,text,read(),engine);
       valid(g);
       if(JSON.stringify(rows)!==JSON.stringify(read()))fail('Tabela zmieniła się. Powtórz zadanie.');
       // Reserve one attempted job. No retries on a lost response.
       g.remaining--;
       const meta={source,requestId,speech,remaining:g.remaining,expiresAt:g.expiresAt,effects:[...effects],policy:g.policy};
       return await execute({p,rows,meta,grantId:g.id,check:()=>valid(g)});
    }finally{active=false}
 }
 return {allow,revoke,run,info};
}
