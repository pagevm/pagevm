'use strict';
// Dedicated scope. Never serve studio, API, personal data or document requests.
const BASE = self.registration.scope;
const SHELL_PREFIX = 'pvm-zetaui:' + BASE;
const SHELL = SHELL_PREFIX + ':17d4-03';
const ENGINE = 'pvm-zeta:' + BASE + ':9ebd9a487e849a24';
const VOICE = new Map([
  ['vendor/vosk.js', 'sha256-KVBFFVJul09MsFPPCIEcTeX7KnQAfApalX21DqqNXQw='],
  ['vendor/pl-0.22.tar.gz', 'sha256-qVjtkciu0ghjAKlwauXS+XRtEyn1uEEZIXNpMB59xvw=']
]);
const UI = new Set([...VOICE.keys(), 'autonomy.mjs', 'session.mjs', 'speech.mjs',
  'grammar.json', 'VOICE-NOTICES.txt', 'demo-office.wav', 'demo-total.wav',
  'demo-audit.wav', 'demo-mixed.wav', 'demo-deny.wav',
  'route.onnx','route.json','router.mjs','route-ui.mjs','ort.wasm.min.mjs',
  'ort-wasm-simd-threaded.wasm','ort-wasm-simd-threaded.mjs','ORT-LICENSE.txt','ORT-NOTICES.txt','index.html', 'app.css', 'app.js', 'uno.js', 'assets.json', 'notices.txt', 'manifest.webmanifest','mark.svg']);
const FILES = new Set(['soffice.wasm', 'soffice.js', 'soffice.data', 'soffice.data.js.metadata', 'zeta.js']);

async function notify(payload) {
  const windows = await self.clients.matchAll({type:'window', includeUncontrolled:true});
  for (const client of windows) {
    if (client.url.startsWith(BASE)) client.postMessage(payload);
  }
}

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(SHELL);
    const large=new Map([...VOICE,['ort-wasm-simd-threaded.wasm','sha256-ca7wSVnFwbbeRhtlOOIFjjBmEANKharSdC0Mf9RTP+Q=']]);
    // Keep peak blob storage low in persistent Chromium profiles. A fresh
    // cache namespace activates only after the last resource is verified.
    const options={cache:'reload',credentials:'omit',redirect:'error'};
    const total=large.size+1;
    let step=0;
    try {
      for(const [name,expected] of large){
        step++;
        await notify({type:'pagevm.install-progress',step,total,name});
        const url=BASE+name;
        const response=await fetch(url,options);
        if(!response.ok)throw Error(name);
        const bytes=await response.arrayBuffer();
        const hash=await crypto.subtle.digest('SHA-256',bytes);
        if('sha256-'+btoa(String.fromCharCode(...new Uint8Array(hash)))!==expected)throw Error(name);
        const type=response.headers.get('Content-Type')||'application/octet-stream';
        await cache.put(url,new Response(bytes,{headers:{'Content-Type':type}}));
      }
      step++;
      await notify({type:'pagevm.install-progress',step,total,name:'składniki interfejsu'});
      const requests=[...UI].filter(name=>!large.has(name)).map(name=>new Request(BASE+name,options));
      await cache.addAll(requests);
    } catch (cause) {
      const detail = cause?.message ? ' (' + cause.message + ')' : '';
      const message = cause?.name === 'QuotaExceededError'
        ? 'Brak wolnego miejsca w pamięci witryny (QuotaExceededError). Zwolnij miejsce na dysku i spróbuj ponownie.'
        : 'Brak lub błąd plików PageVM Local' + detail + '. Sprawdź Vosk, nagrania i wolne miejsce w pamięci witryny.';
      await notify({type:'pagevm.install-failed',message});
      throw new Error(message,{cause});
    }
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith(SHELL_PREFIX + ':') && key !== SHELL) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || !event.request.url.startsWith(BASE)) return;
  const key = event.request.url.slice(BASE.length).split('?')[0] || 'index.html';
  if (!UI.has(key) && !FILES.has(key)) return;
  event.respondWith((async () => {
    const cache = await caches.open(UI.has(key) ? SHELL : ENGINE);
    const hit = await cache.match(BASE + key);
    if (!hit) return new Response('Brakuje składnika instalacji. Wczytaj stronę ponownie.', {status:503});
    const headers = new Headers(hit.headers);
    // Keep isolation on the main response AND the pthread script response.
    headers.set('Cross-Origin-Opener-Policy', 'same-origin');
    headers.set('Cross-Origin-Embedder-Policy', 'require-corp');
    headers.set('Cross-Origin-Resource-Policy', 'same-origin');
    headers.set('X-Content-Type-Options', 'nosniff');
    headers.set('Cache-Control', 'no-store');
    return new Response(hit.body, {headers});
  })());
});
