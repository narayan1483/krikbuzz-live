import fs from 'node:fs';
import crypto from 'node:crypto';
const assets=fs.readdirSync('dist/assets').map(x=>'/assets/'+x);
const urls=['/','/index.html','/icon.svg','/manifest.webmanifest',...assets];
const version=crypto.createHash('sha256').update(urls.join('|')).digest('hex').slice(0,12);
fs.writeFileSync('dist/sw.js',`const CACHE="krikbuzz-${version}";const FILES=${JSON.stringify(urls)};
self.addEventListener("install",e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting())));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith("krikbuzz-")&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{const u=new URL(e.request.url);if(e.request.method!=="GET"||u.origin!==self.location.origin||u.pathname.startsWith("/api/")||u.pathname==="/ws")return;
if(e.request.mode==="navigate"){e.respondWith(fetch(e.request).catch(()=>caches.match("/")));return}
e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)));});`);
