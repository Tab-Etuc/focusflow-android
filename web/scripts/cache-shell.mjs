import { readdir, readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";

const dist = new URL("../dist/", import.meta.url);
const files = [
  "index.html",
  ...(await readdir(new URL("assets/", dist))).map((f) => "assets/" + f),
];
const hash = createHash("sha256");
for (const file of files) hash.update(await readFile(new URL(file, dist)));
const version = "focusflow-shell-" + hash.digest("hex").slice(0, 20);
await writeFile(
  new URL("sw.js", dist),
  `
const VERSION=${JSON.stringify(version)};
const scope=new URL(self.registration.scope);
const assets=${JSON.stringify(files)}.map(file=>new URL(file==="index.html"?"./":file,scope).href);
self.addEventListener("install",event=>event.waitUntil((async()=>{
 const cache=await caches.open(VERSION);
 await cache.addAll(assets);
 await self.skipWaiting();
})()));
self.addEventListener("activate",event=>event.waitUntil((async()=>{
 for(const key of await caches.keys())if(key.startsWith("focusflow-shell-")&&key!==VERSION)await caches.delete(key);
 await self.clients.claim();
})()));
self.addEventListener("fetch",event=>{
 const request=event.request;
 if(request.method!=="GET"||!assets.includes(new URL(request.url).href))return;
 event.respondWith((async()=>{
  const cache=await caches.open(VERSION);
  return await cache.match(request.url,{ignoreVary:true})||await fetch(request);
 })());
});
`,
);
