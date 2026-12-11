/* Mailroom service worker.
 *
 * What it does:
 *   1. Keeps the app's OWN files (the page shell and its hashed scripts/styles) so the app opens even with no signal.
 *   2. Receives photos shared into the app from another app (the Android share sheet) and hands them to the Add screen.
 *
 * What it deliberately does NOT do: touch anything that is not under /app/. Every API call (/documents, /auth, page images,
 * ...) goes straight to the network and is never stored here: those are private letters, and a cache on the device would
 * keep them after sign-out. */

const VERSION = "v1";
const SHELL_CACHE = `mailroom-shell-${VERSION}`;
const ASSET_CACHE = `mailroom-assets-${VERSION}`;
const SHARE_CACHE = "shared-photos"; // short-lived: emptied by the Add screen as soon as it has read the photos
const SHELL = "/app/";

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      // Store the page shell AND the scripts/styles it points to, so the very first install is already enough to open the
      // app with no signal (relying on the browser's own HTTP cache for them would work only until it is cleaned up).
      const shell = await fetch(new Request(SHELL, { cache: "reload" }));
      if (shell.ok) {
        await (await caches.open(SHELL_CACHE)).put(SHELL, shell.clone());
        const html = await shell.text();
        const assets = [...new Set(html.match(/\/app\/assets\/[^"'\s>]+/g) || [])];
        const assetCache = await caches.open(ASSET_CACHE);
        await Promise.all(
          assets.map(async (url) => {
            try {
              const response = await fetch(url);
              if (response.ok) await assetCache.put(url, response);
            } catch {
              /* one asset failing must not stop the install; it is fetched and stored on first use instead */
            }
          }),
        );
      }
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith("mailroom-") && name !== SHELL_CACHE && name !== ASSET_CACHE) await caches.delete(name); // old versions
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return; // never touch other sites

  if (request.method === "POST" && url.pathname === "/app/share") {
    event.respondWith(receiveShare(request));
    return;
  }
  if (request.method !== "GET" || !url.pathname.startsWith("/app/")) return; // the API and everything else: untouched

  if (url.pathname.startsWith("/app/assets/")) {
    event.respondWith(cacheFirst(request)); // hashed file names never change meaning
  } else if (request.mode === "navigate") {
    event.respondWith(networkFirstShell(request));
  }
});

async function cacheFirst(request) {
  const cache = await caches.open(ASSET_CACHE);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok) await cache.put(request, response.clone());
  return response;
}

// The page itself: always try the network first so a new release is picked up, fall back to the stored shell offline.
async function networkFirstShell(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(SHELL_CACHE);
      await cache.put(SHELL, response.clone()); // every /app/... route is the same single page
    }
    return response;
  } catch {
    const cached = await caches.match(SHELL);
    return cached || new Response("Mailroom is offline and has nothing stored yet. Reconnect and open it again.", { status: 503, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
}

// A photo shared from another app arrives as a POST. Keep the images briefly in a cache, then send the person to the Add screen.
async function receiveShare(request) {
  let files = [];
  try {
    const form = await request.formData();
    files = form.getAll("photos").filter((f) => typeof f === "object" && f.type && f.type.startsWith("image/"));
  } catch {
    /* an unreadable share: fall through to an empty Add screen */
  }
  const cache = await caches.open(SHARE_CACHE);
  for (const old of await cache.keys()) await cache.delete(old); // never mix two shares
  for (let i = 0; i < files.length; i++) {
    await cache.put(`/shared/${i}`, new Response(files[i], { headers: { "content-type": files[i].type } }));
  }
  return Response.redirect(files.length ? `/app/add?shared=${files.length}` : "/app/add", 303);
}
