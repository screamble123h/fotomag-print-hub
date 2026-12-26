/* Public static storefront only. Never cache order data, file uploads or API responses. */
'use strict';
const SHELL_REVISION = 'e5d123dffba09229';
const SCOPE = new URL(self.registration.scope);
const CACHE_PREFIX = 'fotomag-public:' + SCOPE.pathname + ':';
const CACHE_NAME = CACHE_PREFIX + SHELL_REVISION;
const LEGACY_NAME = 'fotomag-versioned-code:' + SCOPE.pathname;
const retiredShells = new Set();
const PAGES = new Set(['index.html', 'mugs.html', 'souvenirs.html', 'privacy.html']);
const CODE = new Set([
  'id-fast.js', 'id-fast.css', 'app-shell.css', 'home-v5.css', 'app-shell.js', 'direct-upload.js', 'upload-preview.js', 'upload-preview.css', 'order-session.js',
  'client-tools.js', 'print-options.js', 'mugs.css', 'mug-product.js', 'mugs.js', 'souvenirs.css', 'souvenirs.js', 'mug-catalog.json'
].map(file => 'assets/' + file));
const MEDIA = [
  'assets/fotomag_logo_official.svg', 'assets/manrope-cyrillic.woff2',
  'assets/manrope-latin.woff2', 'assets/wifi-agfa.svg', 'assets/home-approved.webp', 'assets/fm.svg', 'site.webmanifest'
];
const absolute = path => new URL(path, SCOPE).href;

function sourceLinks(text) {
  // Scan static markup/JS, then accept only the enumerated first-party code paths.
  const links = new Set();
  for (const match of text.matchAll(/["'](assets\/[a-z0-9.-]+(?:\?v=[a-z0-9]+)?)["']/g)) {
    if (CODE.has(match[1].split('?')[0])) links.add(match[1]);
  }
  return links;
}

function versionOf(path) {
  const u = new URL(path, SCOPE);
  const local = u.pathname.slice(SCOPE.pathname.length);
  return u.origin === SCOPE.origin && u.pathname.startsWith(SCOPE.pathname) &&
    CODE.has(local) && /^\?v=[a-f0-9]{16}$/.test(u.search) ? u.search.slice(3) : '';
}

async function validVersion(path, response) {
  const version = versionOf(path);
  if (!version) return true;
  const bytes = await response.clone().arrayBuffer();
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return Array.from(hash.slice(0, 8), n => n.toString(16).padStart(2, '0')).join('') === version;
}

async function readStatic(path, signal) {
  const request = new Request(absolute(path), {credentials: 'omit', cache: 'reload', redirect: 'error', signal});
  const response = await fetch(request);
  if (!response.ok || response.type !== 'basic' || response.headers.has('Content-Range')) {
    throw Error('Static resource unavailable');
  }
  const type = response.headers.get('Content-Type')?.split(';')[0] || '';
  const pathname = path.split('?')[0];
  if ((PAGES.has(pathname) && type !== 'text/html') ||
      (pathname.endsWith('.js') && !['application/javascript', 'text/javascript'].includes(type)) ||
      (pathname.endsWith('.css') && type !== 'text/css') ||
      (pathname.endsWith('.json') && type !== 'application/json')) {
    throw Error('Unexpected static file type');
  }
  if (!await validVersion(path, response)) throw Error('Static version mismatch');
  return response;
}

async function installShell() {
  const cache = await caches.open(CACHE_NAME);
  const complete = absolute('.offline-shell-ready');
  if (await cache.match(complete)) return;
  try {
    const seen = new Set();
    let files = [...PAGES, ...MEDIA];
    // Capture the URLs printed in this release, including the lazy upload and catalog scripts.
    while (files.length) {
      for (const path of files) seen.add(path);
      const references = await Promise.all(files.map(async path => {
        const response = await readStatic(path);
        const inspect = PAGES.has(path) || path.split('?')[0].endsWith('.js');
        const embedded = inspect ? sourceLinks(await response.clone().text()) : [];
        await cache.put(absolute(path), response);
        return [...embedded];
      }));
      files = [...new Set(references.flat())].filter(path => !seen.has(path));
    }
    await cache.put(complete, new Response(SHELL_REVISION));
  } catch (error) {
    await caches.delete(CACHE_NAME);
    throw error;
  }
}

// A completed new shell must not wait for an old tab to be closed. Preserve
// only exact versioned code from open older documents; never reload a client.
self.addEventListener('install', event => event.waitUntil((async () => {
  await installShell();
  await self.skipWaiting();
})()));

self.addEventListener('activate', event => event.waitUntil((async () => {
  const keys = await caches.keys();
  const old = keys.filter(key => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME);
  for (const name of old) retiredShells.add(name);
  const open = (await self.clients.matchAll({type:'window',includeUncontrolled:true}))
    .some(client => client.url.startsWith(SCOPE.href));
  if (open && old.length) {
    const legacy = await caches.open(LEGACY_NAME);
    for (const name of old) {
      const cache = await caches.open(name);
      for (const request of await cache.keys()) {
        if (!versionOf(request.url)) continue;
        const response = await cache.match(request);
        if (response && await validVersion(request.url,response)) {
          await legacy.put(request,response);
        }
      }
    }
  } else if (!open) {
    await caches.delete(LEGACY_NAME);
  }
  await Promise.all(old.map(key => caches.delete(key)));
  await self.clients.claim();
})()));

async function cachedCode(cache, path) {
  const key = absolute(path);
  const current = await cache.match(key);
  if (current) return current;
  if (versionOf(path)) {
    const legacy = await caches.open(LEGACY_NAME);
    return legacy.match(key);
  }
}

// Revalidate canonical public HTML. If a deployment is in progress, stage
// only hash-verified code (never HTML or private query strings) before serving
// that document. A complete installed shell remains the offline fallback.
async function freshPage(path, cache) {
  const fallback = await cache.match(absolute(path));
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);
  try {
    const fresh = await readStatic(path, controller.signal);
    const html = await fresh.clone().text();
    if (fallback && html === await fallback.clone().text()) return fresh;
    const seen = new Set();
    let pending = [...sourceLinks(html)];
    while (pending.length) {
      const next = new Set();
      for (const dep of pending) {
        if (seen.has(dep)) continue;
        seen.add(dep);
        if (seen.size > 64 || !versionOf(dep)) throw Error('Incomplete release references');
        let response = await cachedCode(cache, dep);
        if (!response) {
          response = await readStatic(dep, controller.signal);
          await (await caches.open(LEGACY_NAME)).put(absolute(dep), response.clone());
        }
        if (dep.split('?')[0].endsWith('.js')) {
          for (const child of sourceLinks(await response.clone().text())) next.add(child);
        }
      }
      pending = [...next].filter(dep => !seen.has(dep));
    }
    return fresh;
  } catch {
    return fallback || Response.error();
  } finally {
    clearTimeout(timeout);
  }
}

self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== SCOPE.origin ||
      !url.pathname.startsWith(SCOPE.pathname) || request.headers.has('Range') ||
      request.headers.has('Authorization')) return;
  const path = url.pathname.slice(SCOPE.pathname.length) || 'index.html';
  const documentRequest = request.mode === 'navigate' && PAGES.has(path);
  const assetRequest = (CODE.has(path) && /^([?]v=[a-z0-9]+)?$/.test(url.search)) ||
    (MEDIA.includes(path) && !url.search);
  if (!documentRequest && !assetRequest) return;
  event.respondWith(caches.open(CACHE_NAME).then(async cache => {
    if (documentRequest) {
      // An in-flight request handled by the retired worker can reopen an
      // empty obsolete cache after activation. Do not retain that race.
      for (const name of retiredShells) await caches.delete(name);
      return freshPage(path,cache);
    }
    const name=path+url.search;
    const cached=await cachedCode(cache,name);
    if (cached) return cached;
    return versionOf(name) ? readStatic(name) : fetch(request);
  }));
});

// navigator.onLine describes the device network, which can be up while this shop is unreachable.
self.addEventListener('message', event => {
  if (event.data !== 'fotomag-check-storefront' || !event.source?.url?.startsWith(SCOPE.href)) return;
  event.waitUntil((async () => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 4000);
    try {
      const reply = await fetch(absolute('site.webmanifest'), {method: 'HEAD', cache: 'no-store',
        credentials: 'omit', redirect: 'error', signal: controller.signal});
      if (!reply.ok) throw Error('Unavailable');
    } catch {
      event.source.postMessage('fotomag-unreachable');
    } finally {
      clearTimeout(timeout);
    }
  })());
});
