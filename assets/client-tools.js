(() => {
'use strict';

const sheet=document.getElementById('sheet-body');
function quickPortrait(){
 const box=document.getElementById('id-fast');
 if(!box)return;
 import(new URL('assets/id-fast.js?v=d6060620b4bcf490',document.baseURI)).then(m=>m.mount(box)).catch(()=>{
   box.textContent='Быстрый заказ недоступен. Используйте форму ниже.';
 });
}
new MutationObserver(quickPortrait).observe(sheet,{childList:true});
quickPortrait();

function updateDraftLinks() {
const direct = document.getElementById('resume-order');
direct.hidden = !window.FotoMagOrderSession?.read();
try {
document.getElementById('resume-gifts').hidden = !sessionStorage.getItem('fotomag.gifts.v1');
document.getElementById('resume-mug').hidden = !sessionStorage.getItem('fotomag.mug-draft.v1');
} catch {
}
}

if (/Android/i.test(navigator.userAgent)) {
const body = document.getElementById('sheet-body');
const initWifi = () => {
const open = document.getElementById('wifi-open-settings');
if (!open || !open.hidden) return;
const hint = document.getElementById('wifi-connect-help');
open.href = 'intent:#Intent;action=android.settings.WIFI_SETTINGS;category=android.intent.category.BROWSABLE;S.browser_fallback_url=' +
encodeURIComponent(location.href.split('#')[0] + '#wifi-help') + ';end';
open.hidden = false;
document.getElementById('wifi-connect').classList.replace('wifi-connect', 'wifi-copy');
hint.textContent = 'Выберите AGFA в списке сетей. Если список не открылся, откройте Настройки → Wi-Fi.';
open.addEventListener('click', () => {
hint.textContent = 'Выберите AGFA. Если список не открылся: Настройки → Wi-Fi → AGFA. Пароль можно скопировать.';
});
};
if (body) {
new MutationObserver(initWifi).observe(body, {childList:true});
initWifi();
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

if (window.isSecureContext && 'serviceWorker' in navigator &&
location.origin === 'https://screamble123h.github.io' &&
location.pathname.startsWith('/fotomag-print-hub/')) {
let reg, previous = navigator.serviceWorker.controller;
const install = () => navigator.serviceWorker.register('./sw.js',{updateViaCache:'none'}).then(r=>reg=r).catch(()=>{});
document.addEventListener('visibilitychange',()=>{
if(!document.hidden&&navigator.onLine)reg?.update().catch(()=>{});
});
navigator.serviceWorker.addEventListener('controllerchange',()=>{
if(previous)document.getElementById('update-note').hidden=false;
previous=navigator.serviceWorker.controller;
});
if (document.readyState === 'complete') install();
else window.addEventListener('load', install, {once: true});
}
})();
