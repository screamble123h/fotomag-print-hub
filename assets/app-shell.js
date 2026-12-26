(()=>{
'use strict';const U=()=>window.FotoMagDirectUpload;const sheet=document.getElementById('sheet');const sheetBody=document.getElementById('sheet-body');const sheetTitle=document.getElementById('sheet-title');const sheetKicker=document.getElementById('sheet-kicker');const sheetIcon=document.getElementById('sheet-icon');const scroll=document.getElementById('screen-scroll');const toast=document.getElementById('toast');const navButtons=[...document.querySelectorAll('.dock-btn')];if(!sheet||!sheetBody||!sheetTitle||!sheetKicker||!sheetIcon||!scroll)return;const sections=Object.freeze({
photos: { title: 'Печать фотографий', kicker: 'Фотоуслуги', icon: 'photos', route: '#photo-print' },
id450: { title: 'Фото на документы', kicker: 'Ваше фото на любом фоне · 450 ₽', icon: 'id450', route: '#order450' },
documents: { title: 'Документы и PDF', kicker: 'Печать с телефона', icon: 'documents', route: '#documents' },
upload: { title: 'Отправить файлы', kicker: 'Без мессенджеров · прямо с телефона', icon: 'documents', route: '#send-files' },
wifi: { title: 'Бесплатный Wi‑Fi', kicker: 'Для гостей FotoMag', icon: 'wifi', route: '#wifi' },
studio: { title: 'Фото на паспорт', kicker: 'Новая съёмка в FotoMag', icon: 'studio', route: '#id-photo' },
shop: { title: 'Мини-магазин', kicker: 'Будущий раздел', icon: 'shop', route: '#shop' },
personal: { title: 'Ручная отправка', kicker: 'Личная связь', icon: 'personal', route: '#personal-contacts' },
bots: { title: 'Автоматическая отправка', kicker: 'Автоматическое оформление', icon: 'bots', route: '#bots' },
location: { title: 'Где мы находимся', kicker: 'FotoMag · Ижевск', icon: 'location', route: '#location' },
prices: { title: 'Услуги и цены', kicker: 'Прайс FotoMag', icon: 'prices', route: '#prices' },
help: { title: 'Вопросы и ответы', kicker: 'Помощь клиенту', icon: 'help', route: '#help' }
});const hashRoutes=Object.freeze({
'#photo-print':'photos','#photos':'photos','#order450':'id450','#promo450':'id450',
'#id-photo':'studio','#documents':'documents','#docs':'documents','#shop':'shop','#send-files':'upload',
'#personal-contacts':'personal','#direct':'personal','#bots':'bots','#location':'location',
'#prices':'prices','#help':'help','#faq':'help','#wifi':'wifi','#wifi-help':'wifi'
});const get=id=>document.getElementById(id);let active='home';let returnFocus=null;let uploadScriptPromise, uploadErrors=0;let uploadViewId=0;function loadUploadScript(src,type){
return new Promise((resolve,reject)=>{
const script=document.createElement('script');script.src=src;if(type) script.type=type;script.onload=()=>resolve(script);script.onerror=()=>{script.remove();reject();};document.head.appendChild(script);});}
function loadUploadStyle(){
const old=document.getElementById('upload-preview-style');if(old)return old.sheet ? Promise.resolve(old) : new Promise((resolve,reject)=>{
old.addEventListener('load',()=>resolve(old),{once:true});old.addEventListener('error',reject,{once:true});});return new Promise((resolve,reject)=>{
const link=document.createElement('link');link.id='upload-preview-style';link.rel='stylesheet';link.href='assets/upload-preview.css?v=9087fc2270cdba1d';link.onload=()=>resolve(link);link.onerror=()=>{link.remove();reject();};document.head.appendChild(link);});}
function initUploadView(){
const sequence=++uploadViewId;if(!uploadScriptPromise && !U()){
const retry=uploadErrors ? '&retry='+uploadErrors : '';void Promise.all([
loadUploadStyle(),
window.FotoMagUploadPreview ? Promise.resolve() : loadUploadScript('assets/upload-preview.js?v=4b03c70a9616be2f'+retry)
]).then(()=>{
window.FotoMagPreviewReady=true;U()?.refreshPreviews?.();}).catch(()=>{window.FotoMagPreviewReady=false;window.FotoMagUploadPreview?.release?.();});uploadScriptPromise=loadUploadScript('assets/direct-upload.js?v=56fc3bc4d4a2630e'+retry,'module').then(()=>{
if(!U()) throw new Error('Upload unavailable');}).catch(error=>{
uploadErrors++;uploadScriptPromise=null;throw error;});}
Promise.resolve(uploadScriptPromise).then(()=>{
if(sequence===uploadViewId && active==='upload' && sheet.open){U()?.onView();sheetBody.dispatchEvent(new Event('fm-upload-ready'))}}).catch(()=>{
const note=sheetBody.querySelector('#upload-availability');if(sequence===uploadViewId && note){
note.textContent='Форма не загрузилась. Повторите попытку.';get('upload-recheck').textContent='Загрузить форму ещё раз';}
});}
let messageTimer;let openTimer;let idFormat='35x45';const formatOptions=Object.freeze({
'35x45': {label:'35×45 мм',count:8},
'3x4': {label:'3×4 см',count:6},
'4x6': {label:'4×6 см',count:4}
});const isValidFormat=value=>Object.hasOwn(formatOptions, value);const incoming=new URLSearchParams(location.search);function historyContext(){
const s=history.state,c={};if(!s?.view || s.view!==hashRoutes[location.hash])return c;if(isValidFormat(s.format)){
c.format=s.format;if(s.view==='personal' && s.orderFormat) c.orderFormat=formatOptions[s.format];}
if(s.view==='upload' && ['photos','documents','id450'].includes(s.uploadKind)) c.uploadKind=s.uploadKind;return c;}
const initial=historyContext();if(isValidFormat(initial.format)) idFormat=initial.format;else if(isValidFormat(incoming.get('format'))) idFormat=incoming.get('format');function uploadContext(options={}){
const saved=U()?.getState();if(saved?.hasDraft || saved?.pending || saved?.sending || saved?.receipt)return;const kind=options.uploadKind || incoming.get('kind');const select=sheetBody.querySelector('#upload-kind');if(select && ['photos','documents','id450'].includes(kind)) select.value=kind;const format=sheetBody.querySelector('#upload-format');if(format) format.value=idFormat;}
function leaveUpload(){
if(active==='upload') U()?.onLeave();}
function makeOrderText(option){
return `Здравствуйте! Фото на документы с моей фотографии на любом фоне. Формат ${option.label}, ${option.count} шт. на листе 10×15 см. Услуга 450 ₽. Фото прикрепляю. Подтвердите, пожалуйста, подходит ли снимок и когда будет готово.`;}
function updateFormatUI(){
const option=formatOptions[idFormat];const smart=sheetBody.querySelector('a.upload-service-cta');if(smart)smart.hash='fm431='+encodeURIComponent(JSON.stringify({v:1,s:'id',c:{idFormat:idFormat}}));for(const b of sheetBody.querySelectorAll('[data-format]')){
const selected=b.dataset.format===idFormat;b.classList.toggle('is-selected',selected);b.setAttribute('aria-pressed',String(selected));}
const summary=sheetBody.querySelector('#id-format-summary');if(summary) summary.textContent=`Выбрано: ${option.label} — ${option.count} фото на листе 10×15 см.`;const copy=sheetBody.querySelector('#copy-order450');if(copy) copy.dataset.copy=`Фото на документы ${option.label}, ${option.count} шт. — 450 ₽`;}
function updatePersonalContext(option){
const note=sheetBody.querySelector('#personal-service-context');const email=sheetBody.querySelector('#direct-email');const text=sheetBody.querySelector('#personal-order-text');const copy=sheetBody.querySelector('#copy-personal-order');if(text){text.hidden=!option;text.value=option?makeOrderText(option):'';}
if(copy){copy.hidden=!option;copy.dataset.copy=option?makeOrderText(option):'';}
if(option){
if(note) note.textContent=`Фото на документы за 450 ₽. ${option.label} — ${option.count} шт. на 10×15. Прикрепите фото. Дождитесь реквизитов. После перевода обязательно пришлите чек в чат. Помощник проверит оплату и пришлёт фото.`;if(email) email.href='mailto:kodakprint@yandex.ru?subject='+encodeURIComponent('FotoMag — фото на документы 450 ₽')+'&body='+encodeURIComponent(makeOrderText(option));} else {
if(note) note.textContent='Выберите канал, чтобы написать лично Александру.';}
}
function announce(message){
if(!toast)return;toast.textContent=message;toast.classList.add('show');clearTimeout(messageTimer);messageTimer=setTimeout(()=>toast.classList.remove('show'), 2200);}
function selectedDock(section){
const key=['services','reviews','location','home','bots'].includes(section) ? section : 'home';for (const node of navButtons){
const isSelected=node.dataset.action===key;node.classList.toggle('is-active', isSelected);if(isSelected) node.setAttribute('aria-current', 'page');else node.removeAttribute('aria-current');}
}
function openView(section, options={}){
const config=sections[section];const template=get('screen-' + section);if(!config || !template)return;clearTimeout(openTimer);leaveUpload();
active=section;
sheet.classList.toggle("fm-pc",section==="personal"||section==="bots");
sheetKicker.textContent=config.kicker;
sheetTitle.textContent=config.title;
sheetBody.replaceChildren(template.content.cloneNode(true));
if(section==='id450') updateFormatUI();
if(section==='personal') updatePersonalContext(options.orderFormat);
if(section==='upload'){
uploadContext(options);
initUploadView();
}
const sourceIcon=document.querySelector(`[data-action="${config.icon}"] .tile-icon svg`) ||
document.querySelector(`[data-action="${config.icon}"] .dock-icon svg`) ||
(section==='wifi' ? document.querySelector('.wifi-quick svg') : null);
sheetIcon.replaceChildren();
if(sourceIcon) sheetIcon.appendChild(sourceIcon.cloneNode(true));
else sheetIcon.textContent=section==='location' ? '⌖' : section==='help' ? '?' : '✦';
if(!sheet.open){
returnFocus=document.activeElement;
sheet.showModal();
}
sheetBody.scrollTop=0;
selectedDock(section);
if(options.setHash!==false && window.location.hash!==config.route){
try { history.pushState({ view: section, orderFormat: options.orderFormat,
uploadKind: options.uploadKind, format: idFormat }, '', config.route); }
catch (_) { location.hash=config.route; }
}
const closeBtn=get('sheet-close');
if(closeBtn) closeBtn.focus({ preventScroll: true });
}
function closeView(options={}){
clearTimeout(openTimer);
leaveUpload();
if(sheet.open) sheet.close();
active='home';
selectedDock('home');
if(options.resetHash && window.location.hash){
try { history.pushState({ view: 'home' }, '', location.pathname + location.search); }
catch (_) { location.hash=''; }
}
}
function showHome(){
closeView({ resetHash: true });
scroll.scrollTo({ top: 0, behavior: 'smooth' });
}
function openUploadOnLocalFotoMag(section, clicked=false, options={}){
if(section!=='upload' || location.hostname!=='screamble123h.github.io')return false;
const saved=U()?.getState();
const retained=saved?.hasDraft || saved?.pending || saved?.sending || saved?.receipt || window.FotoMagOrderSession?.read();
openView('upload', { ...options, setHash: clicked });
if(clicked){
if(retained){
announce('Открыта ваша заявка.');
return true;
}
const destination=new URL('https://fotomag-izhevsk.dynv6.net:8443/#send-files');
const kind=options.uploadKind || incoming.get('kind') || 'photos';
destination.searchParams.set('kind', ['photos','documents','id450'].includes(kind) ? kind : 'photos');
if(kind==='id450') destination.searchParams.set('format', idFormat);
window.open(destination.href, '_blank', 'noopener,noreferrer');
announce('Откройте форму в сети AGFA.');
}
return true;
}
function navigate(section, orderFormat, uploadKind){
if(section==='souvenirs') { window.location.assign('souvenirs.html'); return; }
if(openUploadOnLocalFotoMag(section, true, {orderFormat, uploadKind}))return;
if(section==='home')return showHome();
if(['services','reviews'].includes(section)){
closeView({resetHash:true});get(section)?.scrollIntoView();selectedDock(section);return;
}
if(sections[section]){
clearTimeout(openTimer);
openTimer=setTimeout(()=>openView(section, { orderFormat, uploadKind }), 95);
}
}
document.addEventListener('click', event=>{
if(active==='upload' && !U() && event.target.closest('#upload-recheck')){
initUploadView();
return;
}
const trigger=event.target.closest('[data-action]');
if(trigger && (!trigger.closest('#sheet-body') || trigger.hasAttribute('data-sheet-nav'))){
event.preventDefault();
if(trigger.id==='quick-online-order'){const u=U()?.getState();if(!u?.hasDraft&&!u?.sending&&!u?.pending&&!u?.receipt)return location.assign('assets/smart-order/index.html#easy');}
const orderFormat=trigger.id==='id450-personal' ? formatOptions[idFormat] : undefined;
navigate(trigger.dataset.action, orderFormat, trigger.dataset.uploadKind);
return;
}
const wifiConnect=event.target.closest('#wifi-connect');
if(wifiConnect && wifiConnect.closest('#sheet-body')){
const hint=sheetBody.querySelector('#wifi-connect-help');
if(!hint)return;
hint.textContent='';
const explain='Не удалось скопировать. Откройте настройки Wi-Fi, выберите AGFA и введите пароль 00001111.';
if(navigator.clipboard?.writeText){
navigator.clipboard.writeText('00001111').then(()=>{
hint.textContent='Пароль скопирован. Откройте настройки Wi-Fi, выберите AGFA и вставьте пароль';
}).catch(()=>{ hint.textContent=explain; });
} else {
hint.textContent=explain;
}
return;
}
const format=event.target.closest('[data-format]');
if(format && format.closest('#sheet-body') && isValidFormat(format.dataset.format)){
idFormat=format.dataset.format;
updateFormatUI();
try {history.replaceState({...history.state, view:active, format:idFormat},'',location.href);}catch(_){}
return;
}
const copy=event.target.closest('[data-copy]');
if(copy){
const value=copy.dataset.copy;
const fallback=()=>{
copy.textContent='Скопируйте подпись вручную: ' + value;
announce('Подпись: ' + value);
};
if(!navigator.clipboard?.writeText)return fallback();
navigator.clipboard.writeText(value).then(()=>{
copy.textContent='Скопировано ✓';
announce('Добавьте подпись к отправляемой фотографии');
}).catch(fallback);
return;
}
});
const pressSelector='button.fm-order-choice,button.app-tile,button.tip-banner,button.dock-btn,button.utility-action,button.sheet-main-cta,button.format-option,button.wifi-quick,button.wifi-copy,a.quick-bot';
document.addEventListener('keydown', event=>{
if(event.key==='Enter' || event.key===' '){
const btn=event.target.closest(pressSelector);
if(btn) btn.classList.add('pressed');
}
});
document.addEventListener('keyup', event=>{
if(event.key==='Enter' || event.key===' '){
event.target.closest('button.pressed')?.classList.remove('pressed');
}
});
document.addEventListener('pointerdown', event=>{
const btn=event.target.closest(pressSelector);
if(btn) btn.classList.add('pressed');
});
const removePress=()=>{
for (const btn of document.querySelectorAll('.pressed')){
setTimeout(()=>btn.classList.remove('pressed'), 120);
}
};
document.addEventListener('pointerup', removePress);
document.addEventListener('pointercancel', removePress);
window.addEventListener('blur', removePress);
document.getElementById('sheet-close')?.addEventListener('click', ()=>closeView({ resetHash: true }));
sheet.addEventListener('click', event=>{
if(event.target===sheet) closeView({ resetHash: true });
});
sheet.addEventListener('close', ()=>{
if(sheet.open)return;
leaveUpload();
active='home';selectedDock('home');
if(window.location.hash && hashRoutes[window.location.hash]){
try {history.replaceState({view:'home'},'',location.pathname+location.search);}catch(_){}
}
if(returnFocus?.isConnected && (document.activeElement===document.body || sheet.contains(document.activeElement)))
returnFocus.focus({preventScroll:true});
});
sheet.addEventListener('cancel', ()=>leaveUpload());
window.addEventListener('popstate', ()=>{
const section=hashRoutes[location.hash];
const context=historyContext();
if(section==='wifi' && active==='wifi' && sheet.open && location.hash==='#wifi-help')return;
if(isValidFormat(context.format)) idFormat=context.format;
if(section && !openUploadOnLocalFotoMag(section, false, context))
openView(section, { ...context, setHash: false });
else if(!section) closeView();
});
window.addEventListener('hashchange', ()=>{
const section=hashRoutes[location.hash];
if(section && section!==active && !openUploadOnLocalFotoMag(section)) openView(section, { setHash: false });
});
if(!openUploadOnLocalFotoMag(hashRoutes[location.hash], false, initial)){
if(hashRoutes[location.hash]) openView(hashRoutes[location.hash], { ...initial, setHash: false });
else selectedDock('home');
}
})();
