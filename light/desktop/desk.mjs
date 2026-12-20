import RFB from '/novnc.mjs';
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=session]').content;
const names={writer:'LibreOffice Writer',calc:'LibreOffice Calc',browser:'Chromium'};
const key='pagevm.light.active.v1';
const office = document.documentElement.dataset.office === '1';
let client, current='home', generation=0, activity;
function notice(message){ $('status').textContent=message }
function launch(name) {
  if(name !== 'home' && !Object.hasOwn(names,name)) name='home';
  if(!office && ['calc','writer'].includes(name)) name='home';
  const gen=++generation;
  if(client){client.disconnect();client=null}
  clearTimeout(activity);
  $('retry').hidden=true;
  $('open').hidden=$('save').hidden=true;
  $('home').hidden=name!=='home';
  $('screen').hidden=name==='home';
  current=name;
  document.querySelectorAll('header [data-app]').forEach(b=>b.classList.toggle('active',b.dataset.app===name));
  try{localStorage.setItem(key,name)}catch{}
  if(name==='home'){notice('Dysk lokalny');return}
  notice('Uruchamianie…');
  $('message').textContent='Otwieram '+names[name]+'…';
  const surface=document.createElement('div');
  surface.style.cssText='height:100%;width:100%';
  $('surface').replaceChildren(surface);
  const c=client=new RFB(surface,'ws://'+location.host+'/view/'+name+'/'+token);
  c.scaleViewport=true;
  c.resizeSession=false;
  c.addEventListener('connect',()=>{
    if(gen!==generation)return;
    c.focus();
    // The X server may already be connected while LibreOffice is starting.
    // Remove the progress label as soon as the first window becomes visible.
    let remaining=160;
    function firstFrame(){
      if(gen!==generation)return;
      const el=surface.querySelector('canvas');
      let drawn=false;
      if(el && el.width>400 && el.height>260){
        try{
          const ctx=el.getContext('2d');
          drawn=[[25,25],[el.width/2,el.height/2],[65,135]].some(([x,y])=>
            ctx.getImageData(x,y,1,1).data.slice(0,3).some(value=>value>12));
        }catch{drawn=true}
      }
      if(!drawn && --remaining>0){activity=setTimeout(firstFrame,600);return}
      $('message').textContent='';
      $('open').hidden=$('save').hidden=name==='browser';
      notice('Ekran połączony · '+names[name]);
    }
    firstFrame();
  });
  c.addEventListener('disconnect',()=>{
    if(gen!==generation)return;
    clearTimeout(activity);
    $('open').hidden=$('save').hidden=true;
    $('retry').hidden=false;
    notice('Rozłączono');
    $('message').textContent='Okno zamknięte lub połączenie przerwane. Wybierz aplikację ponownie.';
  });
}
function officeCommand(key) {
  if(!client||!['writer','calc'].includes(current))return;
  client.focus();
  client.sendKey(0xffe3,'ControlLeft',true);
  client.sendKey(key.charCodeAt(0),'Key'+key.toUpperCase(),true);
  client.sendKey(key.charCodeAt(0),'Key'+key.toUpperCase(),false);
  client.sendKey(0xffe3,'ControlLeft',false);
  notice('Wysłano Ctrl+'+key.toUpperCase());
  clearTimeout(activity);
  activity=setTimeout(()=>notice('Ekran połączony · '+names[current]),2000);
}
$('save').onclick=()=>officeCommand('s');
$('open').onclick=()=>officeCommand('o');
$('how').onclick=()=>$('files').showModal();
$('dismiss').onclick=()=>{$('files').close();client?.focus()};
$('retry').onclick=()=>launch(current);
document.querySelectorAll('[data-app]').forEach(b=>b.onclick=()=>launch(b.dataset.app));
let remembered;
try{remembered=localStorage.getItem(key)}catch{}
$('exit').onclick=()=>{
  if (parent!==window) {
    parent.postMessage({type:'pagevm.desktop.close'},'http://127.0.0.1:8080');
  } else {
    if(history.length>1)history.back();else location.href='http://127.0.0.1:8080/';
  }
};
const requested = new URLSearchParams(location.search).get('app');
launch(requested ?? remembered ?? 'home');
