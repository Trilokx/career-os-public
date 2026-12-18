// Career OS service worker: makes the app installable. It does not cache; your data always comes live from the Mac.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))
self.addEventListener('fetch', () => {})
