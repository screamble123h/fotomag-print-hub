const MiB = 1024 * 1024;
const EXTENSIONS = new Set(['jpg','jpeg','png','webp','heic','heif','pdf','docx','xlsx']);
const FIELD_IDS = ['kind','format','phone','name','comment','consent'];
const ID_FORMATS = Object.freeze({'35x45':'35×45 мм, 8 шт.', '3x4':'3×4 см, 6 шт.', '4x6':'4×6 см, 4 шт.'});
const idHeading = format => Object.hasOwn(ID_FORMATS, format) ? 'Фото на документы ' + ID_FORMATS[format] + ' — 450 ₽' : '';
const validId = value => typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(value);
const get = id => document.getElementById(id);
const form = () => get('direct-upload-form');
const field = key => get('upload-' + key);
const totalSize = files => files.reduce((sum, file) => sum + file.size, 0);
const humanSize = bytes => bytes < 1024 ? bytes + ' Б' : bytes < MiB ? Math.ceil(bytes / 1024) + ' КБ' : (bytes / MiB).toFixed(1).replace('.', ',') + ' МБ';
let endpoint = '';
try {
const url = new URL((document.querySelector('meta[name="fotomag-upload-api"]')?.content || '').trim());
if (url.protocol === 'https:' && !url.username && !url.password && !url.search && !url.hash && url.pathname === '/') endpoint = url.origin;
} catch (_) {}
const state = {view:false, files:[], fileStates:[], fields:null, dirty:false, sending:false, cancelled:false,
pending:null, accepted:null, ready:false, message:'', error:false, availability:'', progress:null};
const tab = window.FotoMagOrderSession, options = window.FotoMagPrintOptions;
const preview = () => window.FotoMagPreviewReady === true ? window.FotoMagUploadPreview : null;
Object.assign(state, tab?.restore());
function saveDraft(stage, order) {
tab?.capture(state.fields, Boolean(state.files.length), stage, order);
}
const requests = {send:new Set(), health:new Set(), poll:new Set()};
let xhr = null, healthRun = 0, pollRun = 0, pollTimer = null, pollWake = null;

function snapshot() {
if (!state.view) return;
state.fields = Object.fromEntries(FIELD_IDS.map(key => {
const el = field(key);
return [key, key === 'consent' ? Boolean(el?.checked) : (el?.value || '')];
}));
state.fields.printOptions = options?.read(state.fields.kind).values;
state.fields.consentVersion = field('consent')?.dataset.consentVersion || '';
}
const hasDraft = () => state.dirty || state.files.length > 0 || ['name','phone','comment'].some(key => state.fields?.[key]);
const locked = () => Boolean(state.sending || state.accepted || state.pending?.submitStarted || state.review);
function getState() {
return {sending:state.sending, pending:Boolean(state.pending || state.review), hasDraft:hasDraft(),
received:Boolean(state.accepted), receipt:state.accepted?.receipt || state.pending?.created?.receipt || state.review || '',
status:state.message, configured:Boolean(endpoint)};
}
function status(message, error = false) {
state.message = message; state.error = error;
if (!state.view) return;
const line = field('status');
line.textContent = message; line.classList.toggle('is-error', error);
}
function controls() {
if (!state.view) return;
const disabled = locked();
for (const el of document.querySelectorAll('#direct-upload-form input, #direct-upload-form select, #direct-upload-form textarea, #direct-upload-form [data-upload-choice]')) el.disabled = disabled;
options?.lock(disabled);
const submit = field('submit'), cancel = field('cancel'), fresh = field('new');
submit.disabled = Boolean(state.sending || !state.ready || state.accepted || state.review);
submit.textContent = state.pending ? 'Продолжить отправку' : 'Отправить в FotoMag';
cancel.hidden = cancel.disabled = !state.sending;
fresh.hidden = !hasDraft() && !state.accepted;
fresh.disabled = state.sending || Boolean(state.pending?.submitStarted);
fresh.textContent = state.review ? 'Закрыть квитанцию и начать новый заказ' : state.accepted ? 'Отправить ещё файлы' : 'Удалить черновик';
field('files').required = !state.files.length;
const bar = field('progress');
bar.hidden = state.progress === null; bar.value = state.progress || 0;
field('availability').textContent = state.availability;
field('recheck').textContent = endpoint ? 'Проверить соединение' : field('local-box')?.hidden===false ? 'Открыть AGFA — параметры укажу заново' : 'Открыть форму в AGFA';
}
function updateFiles() {
if (!state.view) return;
const files = state.files, summary = field('files-summary'), list = field('file-list');
summary.textContent = files.length ? 'Выбрано: ' + files.length + ' файл(ов) · ' + humanSize(totalSize(files)) : 'До 10 файлов по 25 МБ, всего 100 МБ.';
list.replaceChildren();
for (const file of files) {
const item = document.createElement('li'), name = document.createElement('span'), size = document.createElement('span');
name.className = 'upload-file-name'; name.textContent = file.name;
size.className = 'upload-file-size'; size.textContent = humanSize(file.size);
item.append(name, size); list.appendChild(item);
}
options?.decorateFiles?.(list, state.fileStates);
refreshPreviews();
}
function refreshPreviews() {
if (!state.view) return;
const kind = field('kind')?.value || '';
const print = options?.read(kind)?.values || {};
preview()?.render(field('file-list'), state.files, {kind, format:print.format, framing:print.framing});
}
function markFile(index, message) {
state.fileStates[index] = message;
const line = field('file-list')?.children[index]?.querySelector?.('.upload-file-state');
if (line) line.textContent = message;
}
function updateKindChoices() {
if (!state.view) return;
const kind = field('kind').value;
options?.show(kind);
const idPhoto = kind === 'id450';
const formatField = field('format-field');
if (formatField) formatField.hidden = !idPhoto;
const comment = field('comment');
if (comment) comment.maxLength = idPhoto ? 500 - idHeading(field('format')?.value).length - 1 : 500;
for (const button of document.querySelectorAll('#direct-upload-form [data-upload-choice]')) {
const selected = button.dataset.uploadChoice === kind;
button.classList.toggle('is-selected', selected); button.setAttribute('aria-pressed', String(selected));
}
}
function rememberChoice() {
if (!window.history || window.location.hash !== '#send-files') return;
try { window.history.replaceState({...window.history.state, view:'upload', uploadKind:state.fields.kind, format:state.fields.format}, '', window.location.href); } catch (_) {}
}
function restore() {
if (state.fields) for (const key of FIELD_IDS) {
const el = field(key);
if (el) { if (key === 'consent') el.checked = state.fields[key]; else el.value = state.fields[key]; }
}
if (state.fields) options?.apply(state.fields.kind, state.fields.printOptions);
const input = field('files');
if (input && state.files.length && typeof DataTransfer !== 'undefined') {
try { const files = new DataTransfer(); state.files.forEach(file => files.items.add(file)); input.files = files.files; } catch (_) {}
}
updateKindChoices(); updateFiles(); status(state.message, state.error); controls();
}
function onView() {
const node = form();
if (!node || state.view && state.form === node) return;
state.form = node;
const nativeFiles = field('files')?.files;
if (!state.files.length && nativeFiles?.length && !state.pending && !state.accepted) {
state.files = Array.from(nativeFiles);
state.dirty = true;
}
state.view = true;
if (!state.fields || !hasDraft() && !state.pending && !state.accepted && !state.sending) snapshot();
restore();
if (endpoint) void recheck();
else { state.ready = false; state.availability = 'Прямая отправка работает при подключении к Wi-Fi AGFA.'; controls(); }
}
function onLeave() { snapshot(); preview()?.release(); state.view = false; return getState(); }
function abortBucket(bucket) { for (const controller of requests[bucket]) controller.abort(); }
function stopPolling() {
pollRun++; clearTimeout(pollTimer); pollTimer = null;
if (pollWake) { pollWake(false); pollWake = null; }
abortBucket('poll');
}
async function request(path, {method = 'GET', data, token = '', bucket = 'send', timeout = 30000} = {}) {
const controller = new AbortController(); requests[bucket].add(controller);
let expired = false;
const timer = setTimeout(() => { expired = true; controller.abort(); }, timeout);
try {
const headers = {};
if (token) headers.Authorization = 'Bearer ' + token;
if (data) headers['Content-Type'] = 'application/json';
const response = await fetch(endpoint + path, {method, credentials:'omit', cache:'no-store',
headers, body:JSON.stringify(data), signal:controller.signal});
const result = await response.json().catch(() => ({}));
if (response.status === 409 && result.detail?.code === 'stale_confirmation') throw new Error('stale_confirmation');
if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Ошибка сервера ' + response.status + '.');
return result;
} catch (error) {
if (expired) throw new Error('Сервер пока не ответил.');
throw error;
} finally { clearTimeout(timer); requests[bucket].delete(controller); }
}
async function recheck() {
if (!endpoint) return false;
abortBucket('health'); const run = ++healthRun;
state.ready = false; state.availability = 'Проверяем защищённое соединение…'; controls();
try {
const result = await request('/api/health', {bucket:'health', timeout:6500});
if (run !== healthRun) return false;
state.ready = result.accepting_uploads === true;
state.structured = result.supports_print_options === true;
state.manifest = result.confirmation_protocol === 'manifest-v1';
state.availability = state.ready ? 'Приём FotoMag работает.' : 'Приём пока закрыт.';
} catch (_) {
if (run !== healthRun) return false;
state.ready = false; state.availability = 'Нет связи с приёмником. Проверьте AGFA.';
}
const order = state.pending?.submitStarted ? state.pending.created : state.accepted || state.lookup;
if (!state.sending && order && !order.delivered) void pollStatus({created:order}, 0);
controls(); return state.ready;
}
function validate(files) {
if (!files.length) return 'Выберите хотя бы один файл.';
if (files.length > 10) return 'Не более 10 файлов.';
let total = 0;
for (const file of files) {
if (!EXTENSIONS.has(file.name.toLowerCase().split('.').pop())) return 'Неподдерживаемый формат: ' + file.name;
if (!file.size || file.size > 25 * MiB) return 'Файл ' + file.name + ' должен быть не больше 25 МБ.';
total += file.size;
}
return total > 100 * MiB ? 'Всего допустимо 100 МБ.' : '';
}
function put(path, file, token, index, total, sent) {
return new Promise((resolve, reject) => {
const transfer = new XMLHttpRequest(); xhr = transfer;
transfer.open('PUT', endpoint + path); transfer.timeout = 180000;
transfer.setRequestHeader('Authorization', 'Bearer ' + token); transfer.setRequestHeader('Content-Type', 'application/octet-stream');
const finish = error => {
markFile(index - 1, error ? 'Не передан' : 'Загружен в сервис');
if (xhr === transfer) xhr = null;
error ? reject(error) : resolve();
};
transfer.upload.onprogress = event => {
if (!event.lengthComputable || state.cancelled) return;
markFile(index - 1, Math.floor(event.loaded * 100 / file.size) + '%');
state.progress = Math.min(100, Math.floor((sent + event.loaded) * 100 / total)); controls();
status('Отправка файла ' + index + ': ' + file.name + ' · ' + humanSize(event.loaded) + ' / ' + humanSize(file.size));
};
transfer.onload = () => finish(transfer.status >= 200 && transfer.status < 300 ? null : new Error('Сервер не принял файл: ' + file.name));
transfer.onerror = transfer.ontimeout = () => finish(new Error('Связь прервалась: ' + file.name));
transfer.onabort = () => finish(new Error('Передача остановлена.'));
transfer.send(file);
});
}
function delivered(result) { return result.downloaded_to_pc === true && result.status === 'received'; }
function readStatus(order, bucket) {
return request('/api/orders/' + order.order_id + '/status', {token:order.upload_token || order.status_token, bucket, timeout:8000});
}
function applyStatus(attempt, result) {
if (result.status === 'rejected') {
state.pending = null; state.accepted = null; state.review = ''; state.lookup = null; saveDraft();
status('Заявка ' + result.receipt + ' отклонена. Проверьте файлы.', true); controls();
return true;
}
if (result.status === 'pending' && result.downloaded_to_pc === false || delivered(result)) {
accept(attempt, result);
return true;
}
return false;
}
function conflict(created) {
stopPolling(); state.pending = state.accepted = state.lookup = null; state.review = created.receipt;
saveDraft('conflict', created); controls();
status(created.receipt + ': состав изменился. Уточните заказ у сотрудника.', true);
}
function accept(attempt, result) {
if (attempt.created.manifest !== result.confirmed_manifest) { conflict(attempt.created); return; }
const pc = delivered(result) || state.accepted?.delivered === true;
state.accepted = {...attempt.created, delivered:pc};
state.review = '';
state.pending = null; state.progress = 100;
if (pc) state.files.forEach((_, i) => markFile(i, 'Получен магазином'));
saveDraft(pc ? 'delivered' : 'accepted', state.accepted);
status('Заявка ' + state.accepted.receipt + (pc ? ' доставлена на компьютер FotoMag.' : ' принята сервером. Ждём получения магазином.'));
controls();
}
async function pollStatus(attempt, first = 1) {
stopPolling(); const run = pollRun, created = attempt.created;
for (const seconds of [first, 4, 5, 10, 10, 10, 10, 5, 5, 5, 10, 15, 15]) {
const continuePolling = !seconds || await new Promise(resolve => { pollWake = resolve; pollTimer = setTimeout(() => { pollWake = null; resolve(true); }, seconds * 1000); });
if (!continuePolling || run !== pollRun) return;
try {
const result = await readStatus(created, 'poll');
if (run !== pollRun || result.receipt !== created.receipt) return;
if (applyStatus(attempt, result) && (run !== pollRun || result.status !== 'pending')) return;
} catch (_) { if (run !== pollRun) return; }
}
if (run === pollRun) status(created.receipt + (state.accepted ? ' принята сервером.' : ' пока без подтверждения.') + ' Нажмите «Проверить соединение».');
}
async function send(form) {
if (state.sending || state.accepted || state.review) return;
if (!endpoint || !state.ready) return status('Проверьте соединение.', true);
snapshot(); const files = state.files, fields = state.fields;
const problem = validate(files) || tab?.checkSmart?.(fields,files.length); if (problem) return status(problem, true);
if (!form.reportValidity()) return;
if (!fields.consent) return status('Требуется ваше согласие.', true);
const print = options?.read(fields.kind);
if (print?.error) return status(print.error, true);
let comment = [print?.summary, fields.comment.trim()].filter(Boolean).join('\n');
if (fields.kind === 'id450') {
const heading = idHeading(fields.format);
if (!heading) return status('Выберите формат.', true);
const old = Object.keys(ID_FORMATS).map(idHeading).find(text => comment.startsWith(text) && !/^\S/.test(comment.slice(text.length)));
if (old) comment = comment.slice(old.length).trim();
comment = heading + (comment ? '\n' + comment : '');
}
if (comment.length > 500) return status('Сократите пожелание: с параметрами до 500 символов.', true);
const details = {kind:fields.kind || 'documents', phone:fields.phone.trim(), client_name:fields.name.trim(), comment,
consent:true, consent_version:fields.consentVersion, files:files.map(file => ({name:file.name, size:file.size}))};
if (state.manifest) details.confirmation_protocol = 'manifest-v1';
if (state.structured && print && Object.keys(print.values).length) details.print_options = print.values;
const signature = JSON.stringify(details);
if (!state.pending || (!state.pending.submitStarted && (state.pending.signature !== signature || !files.every((file, i) => file === state.pending.files[i])))) {
const random = crypto.getRandomValues(new Uint8Array(32));
state.fileStates = []; updateFiles();
state.pending = {signature, details, files:[...files], nextFile:0, created:null, submitStarted:false,
key:Array.from(random, byte => byte.toString(16).padStart(2, '0')).join('')};
}
const attempt = state.pending;
stopPolling(); state.sending = true; state.cancelled = false; state.progress = 0; controls();
try {
if (!attempt.created) {
status('Оформляем заказ…');
const reply = await request('/api/orders', {method:'POST', data:{...attempt.details, request_key:attempt.key}});
const ids = Array.isArray(reply?.files) ? reply.files.map(file => file?.file_id) : [];
if (!validId(reply?.order_id) || !validId(reply.receipt) || typeof reply.upload_token !== 'string' || !reply.upload_token || ids.length !== attempt.files.length || !ids.every(validId) || new Set(ids).size !== ids.length) throw new Error('Некорректная квитанция.');
attempt.created = reply;
}
const created = attempt.created;
if (attempt.details.confirmation_protocol && !attempt.confirmation) {
attempt.confirmation = await tab.confirm(created, attempt.files);
}
if (attempt.submitStarted) {
const current = await readStatus(created, 'send');
if (current.receipt !== created.receipt) throw new Error('Номер не совпал.');
if (applyStatus(attempt, current)) {
if (state.accepted && current.status === 'pending') void pollStatus(attempt);
return;
}
if (current.status !== 'uploading') throw new Error('Уточните статус.');
}
const total = totalSize(attempt.files);
let sent = totalSize(attempt.files.slice(0, attempt.nextFile));
for (let i = attempt.nextFile; i < attempt.files.length; i++) {
if (state.cancelled) throw new Error('Передача остановлена.');
await put('/api/orders/' + created.order_id + '/files/' + created.files[i].file_id, attempt.files[i], created.upload_token, i + 1, total, sent);
attempt.nextFile = i + 1; sent += attempt.files[i].size;
state.progress = Math.floor(sent * 100 / total); controls();
}
if (state.cancelled) throw new Error('Передача остановлена.');
attempt.submitStarted = true; saveDraft('submitted', created); status('Файлы переданы. Ждём квитанцию…');
const answer = await request('/api/orders/' + created.order_id + '/submit', {method:'POST', data:attempt.confirmation || {}, token:created.upload_token});
if (answer.received !== true || answer.receipt !== created.receipt) throw new Error('Приём не подтверждён.');
accept(attempt, answer); if (state.accepted) void pollStatus(attempt);
} catch (error) {
if (error.message === 'stale_confirmation') return conflict(attempt.created);
const receipt = attempt.created?.receipt || '';
if (state.cancelled) status(attempt.submitStarted ? 'Сервер уже мог принять ' + receipt + '. Проверяем статус.' : 'Передача остановлена. ' + receipt);
else status((error?.message || 'Ошибка передачи.') + ' ' + receipt, true);
if (attempt.submitStarted) void pollStatus(attempt);
} finally { state.sending = false; controls(); }
}
function cancel() {
if (!state.sending) return false;
state.cancelled = true; stopPolling(); healthRun++; abortBucket('health'); abortBucket('send');
if (xhr) xhr.abort();
return true;
}
function newOrder() {
if (state.sending || state.pending?.submitStarted) return false;
const receipt = state.accepted?.receipt;
state.review = ''; state.lookup = null; tab?.clear();
stopPolling(); state.files = []; state.fileStates = []; state.fields = null; state.dirty = false; state.pending = null; state.accepted = null; state.progress = null;
if (state.view) { form()?.reset(); snapshot(); rememberChoice(); }
status(receipt ? receipt + ' принята сервером. Выберите файлы для новой заявки.' : 'Выберите файлы.');
restore(); return true;
}
function openLocalForm(button) {
try {
snapshot(); const url = new URL(button.dataset.formUrl || '');
if (url.protocol !== 'https:' || url.host !== 'fotomag-izhevsk.dynv6.net:8443' || url.pathname !== '/' || url.username || url.password || url.search || url.hash !== '#send-files') throw new Error('Unexpected destination');
if (['photos','documents','id450'].includes(state.fields?.kind)) url.searchParams.set('kind', state.fields.kind);
if (state.fields?.kind==='id450' && Object.hasOwn(ID_FORMATS, state.fields.format)) url.searchParams.set('format', state.fields.format);
const detail=options?.read(state.fields.kind),box=field('local-box'),copy=field('local-settings');
if(!detail||detail.error){status(detail?.error||'Настройки не загрузились. Обновите страницу.',true);return}
const text=[state.fields.kind==='id450'?idHeading(state.fields.format):state.fields.kind==='photos'?'Фотопечать':'Печать документов',detail.summary,state.fields.comment].filter(Boolean).join('\n');
if(box.hidden||copy.value!==text){copy.value=text;box.hidden=false;controls();copy.focus();copy.select();return}
window.open(url.href, '_blank', 'noopener,noreferrer');
status('Выберите файлы в форме AGFA, в этой вкладке они не отправлены.');
} catch (_) { status('Не удалось открыть форму FotoMag.', true); }
}
async function copyLocal(){const box=field('local-settings');box.focus();box.select();try{await navigator.clipboard.writeText(box.value);status('Настройки скопированы. Укажите их в AGFA.')}catch(_){status('Текст выделен. Скопируйте настройки вручную.')}}
document.addEventListener('click', event => {
if(event.target.id==='upload-local-copy'){void copyLocal();return}
const remove = event.target.closest('[data-remove-upload]');
if (remove && remove.closest('#direct-upload-form') && !locked()) {
const index = Number(remove.dataset.removeUpload);
if (!Number.isInteger(index) || index < 0 || index >= state.files.length) return;
state.files.splice(index, 1); state.fileStates.splice(index, 1);
field('files').value = ''; saveDraft(); updateFiles(); controls();
const next = field('file-list').children[Math.min(index, state.files.length - 1)];
(next?.querySelector('button') || field('files')).focus();
return;
}
if (event.target.id === 'upload-files' && !locked()) event.target.value = '';
const button = event.target.closest('#upload-recheck, #upload-cancel, #upload-new, #direct-upload-form [data-upload-choice]');
if (!button || !button.closest('#sheet-body')) return;
if (button.id === 'upload-recheck') { if (endpoint) void recheck(); else openLocalForm(button); return; }
if (button.id === 'upload-cancel') { cancel(); return; }
if (button.id === 'upload-new') { newOrder(); return; }
if (locked()) return;
const kind = button.dataset.uploadChoice;
if (['photos','documents','id450'].includes(kind) && field('kind')) { field('kind').value = kind; state.dirty = true; snapshot(); saveDraft(); rememberChoice(); updateKindChoices(); refreshPreviews(); controls(); }
});
const inputChanged = event => {
if (!state.view || !event.target.closest('#direct-upload-form') || locked()) return;
if (event.target.id === 'upload-files') {
if (event.type !== 'change' || !event.target.files.length) return;
state.files.push(...event.target.files);
updateFiles();
}
state.dirty = true; snapshot(); saveDraft();
if(field('local-box'))field('local-box').hidden=true;
if (event.target.id === 'upload-format' || event.target.id === 'upload-kind') { rememberChoice(); updateKindChoices(); }
if (event.target.id === 'upload-kind' || event.target.id === 'upload-format' || /^print-photos-(format|framing)$/.test(event.target.id)) refreshPreviews();
controls();
};
document.addEventListener('change', inputChanged); document.addEventListener('input', inputChanged);
document.addEventListener('submit', event => { if (event.target.id === 'direct-upload-form') { event.preventDefault(); void send(event.target); } });
window.addEventListener('beforeunload', event => { if (state.sending) { event.preventDefault(); event.returnValue = ''; } });
window.addEventListener('pagehide', () => preview()?.release());
window.FotoMagDirectUpload = Object.freeze({onView, onLeave, getState, cancel, recheck, newOrder, refreshPreviews});
onView();
