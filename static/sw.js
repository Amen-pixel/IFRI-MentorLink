/* Service worker IFRI MentorLink (PWA) — volontairement prudent :
   - jamais de mise en cache des conversations, messages, Socket.IO,
     demandes POST, pages connectées ou données privées ;
   - seuls les fichiers statiques publics (CSS/JS/images/fonts) sont mis en cache ;
   - navigation publique hors ligne : réponse minimale plutôt qu'erreur brute. */
var CACHE = 'mentorlink-pwa-v28';

self.addEventListener('install', function (event) {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
      })
      .then(function () { return self.clients.claim(); })
  );
});

function isPrivatePath(pathname) {
  return pathname === '/dashboard' ||
    pathname === '/profil' || pathname.startsWith('/profil') ||
    pathname === '/matching' || pathname.startsWith('/matching') ||
    pathname === '/messages' || pathname.startsWith('/messages') ||
    pathname === '/conversation' || pathname.startsWith('/conversation') ||
    pathname === '/offres' || pathname === '/offre' || pathname.startsWith('/offre/') ||
    pathname === '/utilisateur' || pathname.startsWith('/utilisateur/') ||
    pathname === '/socket.io' || pathname.startsWith('/socket.io/');
}

self.addEventListener('fetch', function (event) {
  var request = event.request;
  if (request.method !== 'GET') return;

  var url = new URL(request.url);
  var isStatic = url.pathname.startsWith('/static/');

  // Données privées et temps réel : réseau uniquement, jamais de cache, jamais d'interception
  if (!isStatic && (url.pathname.startsWith('/api') || isPrivatePath(url.pathname))) {
    return;
  }

  // Statiques publics : cache d'abord, réseau en réserve (et mise en cache des réponses OK)
  if (url.origin === self.location.origin && isStatic) {
    event.respondWith(
      caches.match(request).then(function (hit) {
        if (hit) return hit;
        return fetch(request).then(function (res) {
          if (res.ok) {
            var clone = res.clone();
            caches.open(CACHE).then(function (c) { c.put(request, clone); });
          }
          return res;
        });
      })
    );
    return;
  }

  // Navigations publiques (accueil, connexion, inscription) : réseau d'abord,
  // repli « hors ligne » plutôt qu'une erreur brute
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(function () {
        return new Response(
          '<!doctype html><html lang="fr"><head><meta charset="utf-8">' +
            '<meta name="viewport" content="width=device-width, initial-scale=1">' +
            '<title>IFRI MentorLink</title></head><body style="font-family:system-ui;text-align:center;padding:3rem 1rem">' +
            '<h1>IFRI MentorLink</h1><p>Vous êtes hors ligne. Vérifiez votre connexion puis réessayez.</p></body></html>',
          { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
        );
      })
    );
  }
});
