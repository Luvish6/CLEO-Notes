const CACHE = "cleo-capture-shell-1"
const SHELL = "/capture/"
const ASSETS = [SHELL,"/static/offline-capture.css","/static/offline-capture.js","/static/capture-queue.js"]
const NAVIGATION = new Set(["/","/preview/","/capture/","/capture"])

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(ASSETS)).then(() => self.skipWaiting()))
})
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith("cleo-capture-shell-") && key !== CACHE)
    .map(key => caches.delete(key)))).then(() => self.clients.claim()))
})
self.addEventListener("fetch", event => {
  const request = event.request
  const url = new URL(request.url)
  if (url.origin !== self.location.origin || request.method !== "GET") return
  if (request.mode === "navigate" && NAVIGATION.has(url.pathname)) {
    event.respondWith(fetch(request).catch(() => caches.open(CACHE).then(cache => cache.match(SHELL))))
  } else if (url.pathname !== SHELL && ASSETS.includes(url.pathname)) {
    event.respondWith(caches.open(CACHE).then(cache => cache.match(request)).then(hit => hit || fetch(request)))
  }
})
