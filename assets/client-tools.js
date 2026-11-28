(() => {
  'use strict';

  function updateDraftLinks() {
    const direct = document.getElementById('resume-order');
    direct.hidden = !window.FotoMagOrderSession?.read();
    try {
      document.getElementById('resume-gifts').hidden = !sessionStorage.getItem('fotomag.gifts.v1');
      document.getElementById('resume-mug').hidden = !sessionStorage.getItem('fotomag.mug-draft.v1');
    } catch {
      // Browsers that disable storage can still place a new order.
    }
  }

  function updateConnection() {
    document.getElementById('offline-note').hidden = navigator.onLine;
    if (navigator.onLine) navigator.serviceWorker?.controller?.postMessage('fotomag-check-storefront');
  }

  navigator.serviceWorker?.addEventListener('message', event => {
    if (event.source !== navigator.serviceWorker.controller) return;
    if (event.data === 'fotomag-unreachable') document.getElementById('offline-note').hidden = false;
  });
  window.addEventListener('pageshow', () => { updateDraftLinks(); updateConnection(); });
  window.addEventListener('fotomag-order-draft', updateDraftLinks);
  window.addEventListener('online', updateConnection);
  window.addEventListener('offline', updateConnection);
  updateDraftLinks();

  // The public storefront can work offline. The shop's upload origin stays live-only.
  if (window.isSecureContext && 'serviceWorker' in navigator &&
      location.origin === 'https://screamble123h.github.io' &&
      location.pathname.startsWith('/fotomag-print-hub/')) {
    const install = () => navigator.serviceWorker.register('./sw.js', {updateViaCache: 'none'}).catch(() => {});
    if (document.readyState === 'complete') install();
    else window.addEventListener('load', install, {once: true});
  }
})();
