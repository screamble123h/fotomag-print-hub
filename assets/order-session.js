/* Reload recovery for this tab. Keep only order settings and a display receipt. */
(() => {
'use strict';
const key='fotomag.order.v1',smartKey='fotomag.smart.plan.43';
const kinds=['photos', 'documents', 'id450'];
const formats=['35x45', '3x4', '4x6'];
const stages=['submitted', 'accepted', 'delivered', 'conflict'];
function settings(input) {
if (!input || !kinds.includes(input.kind)) return null;
const draft = {kind:input.kind, format:formats.includes(input.format) ? input.format : '35x45',
comment:typeof input.comment === 'string' ? input.comment.slice(0, 500) : '', hadFiles:input.hadFiles === true};
const print = window.FotoMagPrintOptions?.sanitize(input.kind, input.printOptions);
if (print && Object.keys(print).length) draft.printOptions = print;
if (typeof input.receipt === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(input.receipt) && stages.includes(input.stage)) {
draft.receipt = input.receipt;
if (typeof input.manifest === 'string' && /^[0-9a-f]{64}$/.test(input.manifest)) draft.manifest = input.manifest;
draft.stage = input.stage;
if (typeof input.orderId === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(input.orderId)
&& typeof input.statusToken === 'string' && /^st1\.[a-f0-9]{64}$/.test(input.statusToken)
&& Number.isSafeInteger(input.expires) && input.expires > Date.now() / 1000 && input.expires <= Date.now() / 1000 + 86460) {
draft.orderId = input.orderId;
draft.statusToken = input.statusToken;
draft.expires = input.expires;
}
}
return draft;
}
function read() {
try {
const raw = window.sessionStorage.getItem(key);
const value = settings(JSON.parse(raw));
if (raw && !value) window.sessionStorage.removeItem(key);
else if (raw && value && JSON.stringify(value) !== raw) window.sessionStorage.setItem(key, JSON.stringify(value));
return value;
}
catch (_) { return null; }
}
function write(input) {
try {
const draft = settings(input);
if (draft) window.sessionStorage.setItem(key, JSON.stringify(draft));
else window.sessionStorage.removeItem(key);
window.dispatchEvent(new Event('fotomag-order-draft'));
return true;
} catch (_) { return false; }
}
function message(draft) {
const stages = {conflict:'состав не совпал', submitted:'результат отправки неизвестен', accepted:'принята сервером', delivered:'доставлена на компьютер'};
if (draft.receipt) return 'Сохранена квитанция ' + draft.receipt + '. По предыдущей проверке: ' + stages[draft.stage] + '. Для уточнения сообщите номер сотруднику.';
return 'Параметры восстановлены.' + (draft.hadFiles ? ' Выберите файлы заново.' : '');
}
function restore() {
const saved = read();
if (!saved) return null;
const lookup = saved.stage !== 'conflict' && saved.statusToken && {receipt:saved.receipt, order_id:saved.orderId, manifest:saved.manifest,
status_token:saved.statusToken, status_expires_at:saved.expires};
return {fields:{...saved, name:'', phone:'', consent:false}, dirty:true, review:saved.receipt || '', lookup, message:message(saved)};
}
function capture(fields, hadFiles, stage, order = {}) {
const {kind, format, comment, printOptions} = fields;
return write({kind, format, comment, printOptions, hadFiles, stage, receipt:order.receipt, orderId:order.order_id, manifest:order.manifest,
statusToken:order.status_token !== order.upload_token ? order.status_token : undefined, expires:order.status_expires_at});
}
async function digest(data) {
const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
}
async function confirm(order, files) {
const revision = order.confirmation_revision;
if (!crypto.subtle || typeof revision !== 'string' || !/^[a-f0-9]{32}$/.test(revision)) throw new Error('Редакция заказа не подтверждена.');
const sha256 = [];
for (const file of files) sha256.push(await digest(await file.arrayBuffer()));
order.manifest = await digest(new TextEncoder().encode(['manifest-v1', revision, ...sha256].join('\n')));
return {revision, sha256};
}
function saveSmart(f,n){
if(!Number.isInteger(n)||n<0||n>10)return false;
const x=settings(f);if(!x)return false;
try{window.sessionStorage.setItem(smartKey,JSON.stringify({n,kind:x.kind,format:x.format,printOptions:x.printOptions||{},comment:x.comment}));return true}catch(_){return false}
}
function checkSmart(f,n){
try{
const raw=window.sessionStorage.getItem(smartKey);if(raw===null)return '';
const x=JSON.parse(raw),p=f.printOptions||{},q=x.printOptions;
if((x.n!==0&&x.n!==n)||n<1||n>10||x.kind!==f.kind||x.kind==='id450'&&x.format!==f.format||!q||Object.keys(p).length!==Object.keys(q).length||Object.keys(q).some(k=>p[k]!==q[k])||typeof x.comment!=='string'||!(f.comment===x.comment||f.comment.startsWith(x.comment+'\n')))
return 'Параметры или число файлов отличаются от Smart Order. Восстановите их или начните новый заказ.';
return '';
}catch(_){return 'Не удалось проверить параметры Smart Order. Начните новый заказ.'}
}
window.FotoMagOrderSession = Object.freeze({read,capture,restore,confirm,saveSmart,checkSmart,clear:()=>{try{window.sessionStorage.removeItem(smartKey)}catch(_){}return write(null)}});
})();
