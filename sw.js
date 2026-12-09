/* Public static storefront only. Never cache order data, file uploads or API responses. */
'use strict';
const SHELL_REVISION = '98e95c2c3caca2a0';
const SCOPE = new URL(self.registration.scope);
const CACHE_PREFIX = 'fotomag-public:' + SCOPE.pathname + ':';
const CACHE_NAME = CACHE_PREFIX + SHELL_REVISION;
const PAGES = new Set(['index.html', 'mugs.html', 'souvenirs.html', 'privacy.html']);
const CODE = new Set([
  'app-shell.css', 'home-v5.css', 'app-shell.js', 'direct-upload.js', 'upload-preview.js', 'upload-preview.css', 'order-session.js',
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

async function readStatic(path) {
  const request = new Request(absolute(path), {credentials: 'omit', cache: 'reload', redirect: 'error'});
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

self.addEventListener('install', event => event.waitUntil(installShell()));
self.addEventListener('activate', event => event.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(key => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
    .map(key => caches.delete(key)));
  // The default waiting lifecycle lets a previous release finish in its open tabs.
})()));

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
  // Cached documents are canonical public HTML. Private query values never become cache keys.
  const key = absolute(documentRequest ? path : path + url.search);
  event.respondWith(caches.open(CACHE_NAME).then(async cache => (await cache.match(key)) || fetch(request)));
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
