const $=id=>document.getElementById(id);
const show=(text,kind)=>{ $('state').textContent=text; $('state').dataset.kind=kind; };
const key=location.hash.slice(1);
let connected=false;
let handled=false;
function recover(message){
  if(handled)return;
  handled=true;
  $('boot').hidden=true;
  clearTimeout(timer);
  if(!connected && location.search!=='?retry=1'){
    show('Ponawiam połączenie…','loading');
    setTimeout(()=>location.replace('/?retry=1#'+key),1500);
    return;
  }
  show(message,'error');
  $('again').hidden=false;
}
$('again').onclick=()=>location.reload();
const timer=setTimeout(()=>recover('Brak obrazu. Sprawdź usługę i ponów połączenie.'),45000);
if(!/^[a-f0-9]{48}$/.test(key)){
  clearTimeout(timer);
  show('Użyj pełnego adresu wyświetlonego w terminalu.','error');
}else connect().catch(()=>recover('Nie udało się uruchomić noVNC. Spróbuj ponownie.'));
async function connect(){
  const {default:RFB}=await import('/novnc/core/rfb.js');
  if(handled)return;
  const c=new RFB($('viewer'),'ws://'+location.host+'/rfb/'+key);
  c.scaleViewport=true;
  c.resizeSession=false;
  c.addEventListener('connect',()=>{
    clearTimeout(timer);
    connected=true;
    firstPaint();
    show('Połączono · 1200 × 756','ready');
    c.focus();
  });
  c.addEventListener('disconnect',()=>recover('Rozłączono. Zamknij drugi podgląd lub sprawdź usługę.'));
  $('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
}

// RFB connect precedes painting the kiosk. Only inspect a small local thumbnail
// until the initial all-white / all-black frame changes. Never send or store it.
function firstPaint(){
  const box=$('boot'), start=performance.now();
  const tile=document.createElement('canvas');
  tile.width=36;tile.height=22;
  const ctx=tile.getContext('2d',{willReadFrequently:true});
  if(!ctx)return;
  box.hidden=false;
  $('hideBoot').onclick=()=>{box.hidden=true; $('viewer').querySelector('canvas')?.focus()};
  function poll(){
    if(box.hidden || handled)return;
    const age=Math.floor((performance.now()-start)/1000);
    $('bootTime').textContent=age+' s';
    if(age>=30)$('bootText').textContent='Połączenie działa. Na wolnym sprzęcie start może potrwać kilka minut. Jeśli ekran pozostanie pusty, sprawdź sh Tiger.sh status i sh Tiger.sh logs.';
    const view=$('viewer').querySelector('canvas');
    if(view?.width>64 && view.height>64){
      try{
        ctx.drawImage(view,0,0,tile.width,tile.height);
        const pixels=ctx.getImageData(0,0,tile.width,tile.height).data;
        let drawn=0;
        for(let i=0;i<pixels.length;i+=4){
          const rgb=pixels[i]+pixels[i+1]+pixels[i+2];
          if(pixels[i+3] && rgb>30 && rgb<735) drawn++;
        }
        if(drawn>5){box.hidden=true;return}
      }catch{box.hidden=true;return}
    }
    setTimeout(poll,age>12?1200:450);
  }
  poll();
}
