// One complete utterance. This module proposes an NL command and never authorizes or executes it.
const endpoint=name=>new URL(name,import.meta.url).href;
let modelPromise, grammarPromise;
const fail=message=>{throw new Error(message)};
const grammar=()=>grammarPromise??=fetch(endpoint('grammar.json'),{credentials:'omit',redirect:'error'}).then(r=>{
  if(!r.ok)fail('Brak gramatyki mowy.');
  return r.json();
}).catch(e=>{grammarPromise=undefined;throw e});

function header(n){
  const buffer=new ArrayBuffer(44+2*n),d=new DataView(buffer);
  const put=(at,text)=>new Uint8Array(buffer,at,text.length).set(new TextEncoder().encode(text));
  put(0,'RIFF');d.setUint32(4,36+n*2,true);put(8,'WAVEfmt ');
  d.setUint32(16,16,true);d.setUint16(20,1,true);d.setUint16(22,1,true);
  d.setUint32(24,16000,true);d.setUint32(28,32000,true);
  d.setUint16(32,2,true);d.setUint16(34,16,true);put(36,'data');d.setUint32(40,n*2,true);
  return buffer;
}

async function normalize(blob){
  if(!(blob instanceof Blob)||blob.size<48||blob.size>4194304)fail('Wybierz nagranie do 4 MiB.');
  let bytes=await blob.arrayBuffer();
  const n=(bytes.byteLength-44)/2;
  if(!(Number.isInteger(n)&&n>=4800&&n<=320000&&
    new Uint8Array(header(n),0,44).every((v,i)=>new Uint8Array(bytes,0,44)[i]===v))){
    const ctx=new OfflineAudioContext(1,1,16000);
    const buffer=await ctx.decodeAudioData(bytes);
    if(buffer.length<4800||buffer.length>320000||buffer.numberOfChannels>2)
      fail('Nagraj od 0,3 do 20 s mowy mono lub stereo.');
    bytes=header(buffer.length);
    const pcm=new DataView(bytes,44);
    const left=buffer.getChannelData(0),right=buffer.getChannelData(buffer.numberOfChannels-1);
    for(let i=0;i<buffer.length;i++)pcm.setInt16(2*i,Math.min(32767,Math.max(-32768,Math.round((left[i]+right[i])*16384))),true);
  }
  const pcm=new DataView(bytes,44);
  for(let i=0;i<pcm.byteLength;i+=2)if(Math.abs(pcm.getInt16(i,true))>=160)return bytes;
  fail('Brak sygnału dźwiękowego.');
}

function load(){
  return modelPromise??=(async()=>{
    if(!globalThis.Vosk)await new Promise((resolve,reject)=>{
      const s=document.createElement('script');
      s.src=endpoint('vendor/vosk.js');s.onload=resolve;
      s.onerror=()=>reject(Error('Brak biblioteki Vosk.'));document.head.append(s);
    });
    return new Promise((resolve,reject)=>{
      const model=new globalThis.Vosk.Model(endpoint('vendor/pl-0.22.tar.gz'),-1);
      const timeout=setTimeout(()=>bad(),150000);
      function bad(){clearTimeout(timeout);model.terminate();reject(Error('Brak modelu głosu PL lub pamięci.'))}
      model.on('load',e=>{clearTimeout(timeout);if(e.result)resolve(model);else bad()});
      model.on('error',()=>{if(!model.ready)bad()});
    });
  })().catch(e=>{modelPromise=undefined;throw e});
}

function checkGaps(data,words){
  // Use 10 ms RMS frames. Eight voiced frames in a single unaligned gap
  // may signal a word that the acoustic model omitted.
  let peak=0,prev=0;
  for(const sample of data)peak=Math.max(peak,Math.abs(sample));
  const threshold=peak*peak*160/1600;
  const end=data.length/16000;
  for(const word of [...words,{start:end,end}]){
    const from=Math.floor(word.start*16000),to=Math.floor(word.end*16000);
    if(!(0<=from&&from<=to&&to<=data.length))fail('Niepewne znaczniki czasu mowy.');
    let count=0;
    for(let i=prev;i+160<=from;i+=160){
      let sum=0;
      for(let j=i;j<i+160;j++)sum+=data[j]*data[j];
      if(sum>threshold&&++count>=8)fail('Nierozpoznany fragment nagrania. Powtórz całą frazę.');
    }
    prev=to;
  }
}

async function browser(bytes,spec){
  const model=await load();
  const words=[...Object.keys(spec.phrases),...spec.reject,'[unk]'];
  const rec=new model.KaldiRecognizer(16000,JSON.stringify(words));
  const pcm=new DataView(bytes,44);
  const data=new Float32Array(pcm.byteLength/2+7200);
  for(let i=0;i<pcm.byteLength/2;i++)data[i+4000]=pcm.getInt16(i*2,true)/32768;
  try {
    const result=await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error('Dekoder mowy nie odpowiedział.')),120000);
      rec.on('error',()=>{clearTimeout(timer);reject(Error('Błąd dekodowania.'))});
      rec.on('result',e=>{clearTimeout(timer);resolve(e.result)});
      rec.setWords(true);
      rec.acceptWaveformFloat(data,16000);
      rec.retrieveFinalResult();
    });
    if(!result?.result?.length || result.result.map(w=>w.word).join(' ')!==result.text ||
        result.result.some(w=>!(w.conf>=.85&&w.conf<=1))) fail('Niepewne rozpoznanie mowy.');
    checkGaps(data,result.result);
    return {transcript:result.text,backend:'vosk-wasm-pl',minConfidence:Math.min(...result.result.map(w=>w.conf))};
  } finally {rec.remove()}
}

export async function recognize(blob,remote=null){
  const begin=performance.now();
  const spec=await grammar();
  const bytes=await normalize(blob);
  const seconds=(bytes.byteLength-44)/32000;
  const result=remote?await remote(bytes):await browser(bytes,spec);
  const transcript=result?.transcript;
  if(typeof transcript!=='string'||!Object.hasOwn(spec.phrases,transcript)||!Object.hasOwn(spec.dsl,transcript))
    fail('Nie rozpoznano pełnej dozwolonej frazy.');
  const command=spec.phrases[transcript],dsl=[...spec.dsl[transcript]];
  if(result.command!==undefined && result.command!==command || result.dsl!==undefined && JSON.stringify(result.dsl)!==JSON.stringify(dsl))
    fail('Niezgodne gramatyki mowy.');
  return {...result,transcript,command,dsl,seconds,backend:remote?'vosk-native-pl':'vosk-wasm-pl',ms:Math.round((performance.now()-begin)*100)/100};
}

// Use in the Office tab where a second large WebAssembly module is active.
// The STT benchmark deliberately measures both cold and retained-model costs.
export async function releaseVoice(){
  if(!modelPromise)return;
  const previous=modelPromise;modelPromise=undefined;
  const model=await previous.catch(()=>null);
  if(model){
    // vosk-browser exposes the dedicated Worker on Model. Terminate it even
    // when the wrapper only posts a shutdown message to its event queue.
    try{model.terminate()}finally{model.worker?.terminate?.()}
  }
}
