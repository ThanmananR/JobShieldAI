// Phase 1 installability hook. Sensitive workspace data is always fetched from the network.
self.addEventListener('fetch', (event) => {
  if (event.request.method === 'GET') event.respondWith(fetch(event.request))
})
