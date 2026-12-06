#!/usr/bin/env node
'use strict';
/* Contract tests for the browser upload module: no browser, network or customer data. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {createHash, webcrypto} = require('node:crypto');
const source = fs.readFileSync(path.join(__dirname, '../assets/direct-upload.js'), 'utf8');
const sessionSource = fs.readFileSync(path.join(__dirname, '../assets/order-session.js'), 'utf8');
const response = (body, status = 200) => ({ok:status >= 200 && status < 300, status, json:async () => body});
const flush = async () => { for (let i = 0; i < 100; i++) await Promise.resolve(); };
const HANG = Symbol('pending response');

function fixture(options = {}) {
  const events = new Map(), windowEvents = new Map(), requests = [], puts = [], tabs = [], copies = [], timers = new Map();
  let nodes, choices, time = 0, timerId = 0, createCount = 0, submitCount = 0, statusCount = 0;
  class Element {
    constructor(id = '') { this.id = id; this.value = ''; this.checked = false; this.files = []; this.dataset = {}; this.disabled = false; this.hidden = false; this.textContent = ''; this.children = []; this.attributes = {}; this.classList = {toggle:() => {}}; }
    setAttribute(name, value) { this.attributes[name] = value; }
    append(...children) { this.children.push(...children); }
    appendChild(child) { this.children.push(child); }
    replaceChildren(...children) { this.children = children; }
    focus() { this.focused = true; }
    select() { this.selected = true; }
    closest(selector) {
      if (selector === '#sheet-body') return nodes.get('sheet-body');
      if (selector === '#direct-upload-form') return nodes.get('direct-upload-form');
      if (selector.includes('[data-upload-choice]') && this.dataset.uploadChoice) return this;
      return selector.split(',').some(part => part.trim() === '#' + this.id) ? this : null;
    }
  }
  function mount() {
    nodes = new Map(['sheet-body','direct-upload-form','upload-kind','upload-format','upload-phone','upload-name','upload-comment','upload-consent','upload-files','upload-submit','upload-cancel','upload-new','upload-status','upload-availability','upload-recheck','upload-progress','upload-files-summary','upload-file-list','upload-local-box','upload-local-settings','upload-local-copy'].map(id => [id, new Element(id)]));
    nodes.get('upload-local-box').hidden = true;
    nodes.get('upload-kind').value = 'photos';
    nodes.get('upload-consent').dataset.consentVersion = '2026-11-26';
    nodes.get('upload-recheck').dataset.formUrl = 'https://fotomag-izhevsk.dynv6.net:8443/#send-files';
    nodes.get('direct-upload-form').reportValidity = () => true;
    nodes.get('direct-upload-form').reset = () => {
      for (const key of ['kind','format','phone','name','comment']) nodes.get('upload-' + key).value = key === 'kind' ? 'photos' : '';
      nodes.get('upload-consent').checked = false; nodes.get('upload-files').files = [];
    };
    choices = ['photos','documents','id450'].map(kind => { const el = new Element(); el.dataset.uploadChoice = kind; return el; });
  }
  mount();
  if (options.earlyFiles) nodes.get('upload-files').files = options.earlyFiles;
  const document = {
    getElementById:id => nodes.get(id),
    querySelector:selector => selector.startsWith('meta') ? {content:options.endpoint === undefined ? 'https://receiver.test/' : options.endpoint} : null,
    querySelectorAll:selector => selector.includes('input,') ? [...['kind','format','phone','name','comment','consent','files'].map(key => nodes.get('upload-' + key)), ...choices] : choices,
    createElement:() => new Element(),
    addEventListener:(type, handler) => events.set(type, [...events.get(type) || [], handler])
  };
  const created = body => ({order_id:'order-1', receipt:'FM-TEST-1', upload_token:'test-only-token', files:body.files.map((file, i) => ({file_id:'file-' + i}))});
  async function fetch(url, init) {
    const requestPath = new URL(url).pathname, data = init.body ? JSON.parse(init.body) : undefined;
    const call = {path:requestPath, at:time, method:init.method, data, auth:init.headers.Authorization, aborted:false}; requests.push(call);
    if (requestPath === '/api/orders') createCount++;
    if (requestPath.endsWith('/submit')) submitCount++;
    if (requestPath.endsWith('/status')) statusCount++;
    return new Promise((resolve, reject) => {
      const abort = () => { call.aborted = true; const error = new Error('Aborted'); error.name = 'AbortError'; reject(error); };
      init.signal.addEventListener('abort', abort, {once:true});
      if (init.signal.aborted) return abort();
      let body;
      try {
        body = options.fetch?.({path:requestPath, time, data, createCount, submitCount, statusCount, created});
        if (body === HANG) return;
        if (body instanceof Error) throw body;
        if (body === undefined) {
          if (requestPath === '/api/health') body = {accepting_uploads:true};
          else if (requestPath === '/api/orders') body = created(data);
          else if (requestPath.endsWith('/submit')) body = {received:true, receipt:'FM-TEST-1'};
          else if (requestPath.endsWith('/status')) body = {receipt:'FM-TEST-1', status:'uploading', downloaded_to_pc:false};
          else throw new Error('Unexpected request: ' + requestPath);
        }
        Promise.resolve().then(() => resolve(response(body)));
      } catch (error) { reject(error); }
    });
  }
  class XHR {
    constructor() { this.upload = {}; this.status = 200; this.aborted = false; }
    open(method, url) { this.path = new URL(url).pathname; }
    setRequestHeader() {}
    send(file) {
      const record = {path:this.path, file, xhr:this}; puts.push(record);
      const action = options.put?.(record, puts.length);
      if (action === HANG) return;
      queueMicrotask(() => {
        if (this.aborted) return;
        if (action === 'error') return this.onerror();
        this.upload.onprogress?.({lengthComputable:true, loaded:file.size}); this.onload();
      });
    }
    abort() { this.aborted = true; this.onabort?.(); }
  }
  const window = {open:(...args) => { tabs.push(args); return null; }, addEventListener:(type, handler) => windowEvents.set(type, handler)};
  if(options.endpoint==='')window.FotoMagPrintOptions = {read:() => options.print || {values:{},summary:''}, show:() => {}, apply:() => {}, lock:() => {},sanitize:(_,value)=>value||{}};
  if (options.storage) {
    window.sessionStorage = options.storage;
    window.dispatchEvent = () => {};
  }
  const context = vm.createContext({document, window, fetch, XMLHttpRequest:XHR, URL, Event, AbortController, crypto:webcrypto, Uint8Array, TextEncoder,
    navigator:{clipboard:{writeText:async text => {if(options.clipboardDenied)throw Error('Denied');copies.push(text);}}},
    setTimeout:(fn, delay) => { const id = ++timerId; timers.set(id, {at:time + delay, fn}); return id; }, clearTimeout:id => timers.delete(id)});
  if (options.storage) vm.runInContext(sessionSource, context, {filename:'order-session.js'});
  vm.runInContext(source, context, {filename:'direct-upload.js'});
  const emit = (type, target) => { const event = {type, target:typeof target === 'string' ? nodes.get(target) : target, preventDefault:() => {}}; for (const handler of events.get(type) || []) handler(event); };
  return {
    session:window.FotoMagOrderSession, api:window.FotoMagDirectUpload, requests, puts, tabs, copies, timers,
    node:id => nodes.get(id),
    click:id => emit('click', id),
    fill:(key, value) => { const el = nodes.get('upload-' + key); if (key === 'consent') el.checked = value; else el.value = value; emit('input', el); },
    files:files => { nodes.get('upload-files').files = files; emit('change', 'upload-files'); },
    submit:() => emit('submit', 'direct-upload-form'),
    beforeUnload:() => { let prevented = false; windowEvents.get('beforeunload')({preventDefault:() => { prevented = true; }}); return prevented; },
    reopen:() => { window.FotoMagDirectUpload.onLeave(); mount(); window.FotoMagDirectUpload.onView(); },
    tick:async delta => {
      const end = time + delta; let iterations = 0;
      while (true) {
        const next = [...timers].filter(([, timer]) => timer.at <= end).sort((a,b) => a[1].at - b[1].at)[0];
        if (!next) break;
        assert.ok(++iterations < 100, 'Timer loop did not settle');
        time = next[1].at; timers.delete(next[0]); next[1].fn(); await flush();
      }
      time = end; await flush();
    }
  };
}
const file = (name, size = 1024) => ({name, size});
async function prepare(f, files = [file('нейтральный.jpg'), file('документ.pdf')]) {
  await flush(); f.files(files); f.fill('consent', true); await flush();
}

(async () => {
  {
    const revision = 'ab'.repeat(16), statusToken = 'st1.' + 'c'.repeat(64);
    const hash = value => createHash('sha256').update(value).digest('hex');
    const bytes = [Buffer.from('%PDF-A'), Buffer.from('%PDF-B')];
    const hashes = bytes.map(hash);
    const manifest = hash(['manifest-v1', revision, ...hashes].join('\n'));
    const files = bytes.map(data => Object.assign(new Blob([data]), {name:'neutral.pdf'}));
    for (const conflictAt of ['none','submit','reload']) {
      const values = new Map();
      const storage = {getItem:key => values.get(key) ?? null, setItem:(key,value) => values.set(key,value), removeItem:key => values.delete(key)};
      const f = fixture({storage, fetch:({path, data, created}) => {
        if (path === '/api/health') return {accepting_uploads:true, confirmation_protocol:'manifest-v1'};
        if (path === '/api/orders') return {...created(data), confirmation_revision:revision, status_token:statusToken,
          status_expires_at:Math.floor(Date.now()/1000) + 3600};
        if (path.endsWith('/submit')) return {received:true, receipt:'FM-TEST-1', confirmed_manifest:conflictAt === 'submit' ? '0'.repeat(64) : manifest};
      }});
      await prepare(f, files); f.submit();
      // Native WebCrypto completes outside the simulated clock.
      for (let n = 0; n < 100 && f.api.getState().sending; n++) await new Promise(resolve => setTimeout(resolve, 10));
      assert.equal(f.api.getState().sending, false);
      assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1);
      assert.equal(f.requests.find(r => r.path === '/api/orders').data.confirmation_protocol, 'manifest-v1');
      assert.deepEqual(f.puts.map(r => r.file), files);
      assert.deepEqual(f.requests.filter(r => r.path.endsWith('/submit')).map(r => r.data), [{revision,sha256:hashes}]);
      assert.equal(f.session.read().manifest, manifest);
      assert.equal(f.api.getState().received, conflictAt !== 'submit');
      if (conflictAt === 'submit') assert.match(f.api.getState().status, /состав изменился/);
      const next = fixture({storage, fetch:({path}) => {
        if (path.endsWith('/status')) return {receipt:'FM-TEST-1', status:'received', downloaded_to_pc:true,
          confirmed_manifest:conflictAt === 'reload' ? '0'.repeat(64) : manifest};
      }});
      await flush(); next.submit(); await flush();
      assert.equal(next.requests.filter(r => r.method !== 'GET').length, 0);
      assert.equal(next.puts.length, 0);
      const reads = next.requests.filter(r => r.path.endsWith('/status'));
      assert.deepEqual(reads.map(r => r.auth), conflictAt === 'submit' ? [] : ['Bearer ' + statusToken]);
      assert.equal(next.session.read().stage, conflictAt === 'none' ? 'delivered' : 'conflict');
      assert.match(next.api.getState().status, conflictAt === 'none' ? /доставлена на компьютер/ : /состав/);
    }
    console.log('PASS T42 negotiated manifest binds ordered file bytes and revision; conflicting submit and F5 cannot confirm an order');
  }
  {
    let offline = true;
    const f = fixture({fetch:({path}) => {
      if (path.endsWith('/submit')) return new Error('Submit response lost');
      if (path.endsWith('/status')) return offline ? new Error('Network offline') : {receipt:'FM-TEST-1', status:'received', downloaded_to_pc:true};
      if (path === '/api/health') return {accepting_uploads:offline};
    }});
    await prepare(f); f.submit(); await flush(); await f.tick(150000);
    const reads = f.requests.filter(r => r.path.endsWith('/status'));
    assert.ok(reads.length >= 8 && reads.at(-1).at >= 100000);
    assert.match(f.api.getState().status, /без подтверждения.*Проверить соединение/);
    assert.equal(f.api.getState().received, false);
    offline = false; f.click('upload-recheck'); await flush();
    assert.equal(f.api.getState().receipt, 'FM-TEST-1');
    assert.match(f.api.getState().status, /доставлена на компьютер/);
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1);
    assert.equal(f.requests.filter(r => r.path.endsWith('/submit')).length, 1);
    assert.equal(f.puts.length, 2);
    console.log('PASS A01/T02: exhausted status retries, lost submit, closed intake, original order delivered');
  }
  for (const writtenAt of [55000, 61000, 65000, 90000, Infinity]) {
    const f = fixture({fetch:({path, time}) => path.endsWith('/status') ? {
      receipt:'FM-TEST-1', status:time >= writtenAt ? 'received' : 'pending', downloaded_to_pc:time >= writtenAt
    } : undefined});
    await prepare(f); f.submit(); await flush(); await f.tick(150000);
    const reads = f.requests.filter(r => r.path.endsWith('/status'));
    assert.ok(reads[0].at <= 2000, 'First automatic lookup within two seconds');
    assert.equal(f.api.getState().receipt, 'FM-TEST-1');
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1);
    assert.equal(f.requests.filter(r => r.path.endsWith('/submit')).length, 1);
    assert.equal(f.puts.length, 2);
    if (Number.isFinite(writtenAt)) {
      assert.match(f.api.getState().status, /доставлена на компьютер/);
      assert.ok(reads.at(-1).at >= writtenAt && reads.at(-1).at <= writtenAt + 15000);
    } else {
      assert.ok(reads.at(-1).at >= 100000 && reads.length <= 16);
      assert.match(f.api.getState().status, /принята сервером.*Проверить соединение/);
      assert.doesNotMatch(f.api.getState().status, /доставлена на компьютер/);
    }
    assert.equal(f.timers.size, 0);
  }
  console.log('PASS automatic status spans the one-minute receiver cycle; same receipt at 55/61/65/90 s; action after timeout');
  for (const slot of ['file-0', '', 'невозможный', 123, null]) {
    const f = fixture({fetch:({path, data, created}) => {
      if (path === '/api/orders') return {...created(data), files:[{file_id:'file-0'}, {file_id:slot}]};
    }});
    const twice = file('нейтральный.jpg');
    await prepare(f, [twice, twice]); f.submit(); await flush();
    assert.equal(f.puts.length, 0);
    assert.equal(f.requests.filter(r => r.path.endsWith('/submit')).length, 0);
    assert.equal(f.api.getState().received, false);
  }
  {
    const twice = file('нейтральный.jpg');
    const f = fixture({earlyFiles:[twice]});
    await flush(); f.files([]); f.files([twice]); f.fill('consent', true); f.submit(); await flush();
    assert.equal(f.puts.length, 2);
    assert.equal(f.puts[0].file, twice); assert.equal(f.puts[1].file, twice);
    assert.notEqual(f.puts[0].path, f.puts[1].path);
    console.log('PASS T05/T16/T23: both intentional copies retained; early files imported; malformed/duplicate slots rejected before PUT');
  }
  for (const recovery of ['valid','legacy','expired','same']) {
    const stored = new Map();
    const storage = {getItem:k => stored.get(k) ?? null, setItem:(k,v) => stored.set(k,v), removeItem:k => stored.delete(k)};
    const statusToken = 'st1.' + 'a'.repeat(64);
    const expires = Math.floor(Date.now() / 1000) + (recovery === 'expired' ? -1 : 3600);
    const f = fixture({storage, fetch:({path, data, created}) => {
      if (path === '/api/orders') return {...created(data), ...(recovery !== 'legacy' && {status_token:statusToken,status_expires_at:expires}),
        ...(recovery === 'same' && {upload_token:statusToken})};
      if (path.endsWith('/submit')) return new Error('Connection lost');
    }});
    await prepare(f);
    f.fill('kind', 'documents'); f.fill('comment', 'Два экземпляра');
    f.fill('phone', 'private-phone'); f.fill('name','private-name');
    f.submit(); await flush();
    const serialized = [...stored.values()].join('');
    assert.doesNotMatch(serialized, /private-|test-only-token|consent|нейтральный|документ.pdf|request_key|upload_token/);
    assert.equal(serialized.includes(statusToken), recovery === 'valid');
    const next = fixture({storage, fetch:({path}) => {
      if (path === '/api/health') return {accepting_uploads:false};
      if (path.endsWith('/status')) return {receipt:'FM-TEST-1', status:'received', downloaded_to_pc:true};
    }});
    await flush(); next.submit(); await flush();
    assert.equal(next.api.getState().receipt, 'FM-TEST-1');
    assert.equal(next.requests.filter(r => r.method !== 'GET').length, 0);
    assert.equal(next.puts.length, 0); assert.equal(next.node('upload-submit').disabled, true);
    const reads = next.requests.filter(r => r.path.endsWith('/status'));
    assert.equal(reads.length, recovery === 'valid' ? 1 : 0);
    if (recovery === 'valid') {
      assert.equal(reads[0].auth, 'Bearer ' + statusToken);
      assert.match(next.api.getState().status, /доставлена на компьютер/);
    } else assert.match(next.api.getState().status, /Уточн|уточн/);
    assert.equal(next.api.newOrder(), true); assert.equal(stored.size, 0);
  }
  console.log('PASS F5 recovery performs only GET with a distinct unexpired status right; legacy/expired receipt stays visible; reset clears it');
  {
    let recovered = false;
    const f = fixture({fetch:({path}) => {
      if (path.endsWith('/submit')) return new Error('Submit reply lost');
      if (path.endsWith('/status')) return recovered
        ? {receipt:'FM-TEST-1', status:'rejected', downloaded_to_pc:false}
        : {receipt:'FM-TEST-1', status:'unknown', downloaded_to_pc:false};
    }});
    await prepare(f); f.submit(); await flush(); f.submit(); await flush();
    assert.equal(f.requests.filter(r => r.path.endsWith('/submit')).length, 1);
    recovered = true; f.click('upload-recheck'); await flush();
    assert.equal(f.api.getState().received, false); assert.equal(f.api.getState().pending, false);
    assert.match(f.api.getState().status, /отклонена/);
    assert.equal(f.node('upload-files').disabled, false);
    assert.equal(f.node('upload-file-list').children.length, 2);
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1);
    console.log('PASS unknown status never resubmits; confirmed rejection unlocks original selections for correction');
  }

  for (const [format, label] of [['35x45','35×45 мм, 8 шт.'], ['3x4','3×4 см, 6 шт.'], ['4x6','4×6 см, 4 шт.']]) {
    for (const note of ['', 'Сделайте срочно', 'Фото на документы 35×45 мм, 8 шт. — 450 ₽\nБез ретуши', 'Фото на документы 35×45 мм, 8 шт. — 450 ₽ Без ретуши']) {
      const f = fixture(); await prepare(f);
      f.fill('kind', 'id450'); f.fill('format', format); f.fill('comment', note);
      f.submit(); await flush();
      const body = f.requests.find(r => r.path === '/api/orders').data;
      const expectedNote = note.startsWith('Фото на документы') ? 'Без ретуши' : note;
      assert.equal(body.kind, 'id450');
      assert.equal(body.comment, 'Фото на документы ' + label + ' — 450 ₽' + (expectedNote ? '\n' + expectedNote : ''));
      assert.equal(f.node('upload-format').disabled, true);
    }
  }
  {
    const f = fixture(); await prepare(f);
    f.fill('kind', 'id450'); f.fill('format', 'constructor'); f.submit(); await flush();
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 0);
    f.fill('format', '4x6'); f.fill('comment', 'я'.repeat(500)); f.submit(); await flush();
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 0);
    assert.equal(f.node('upload-comment').value.length, 500, 'Never truncate client instructions');
    f.fill('comment', 'я'.repeat(500 - 'Фото на документы 4×6 см, 4 шт. — 450 ₽'.length - 1));
    f.submit(); await flush();
    assert.equal(f.requests.find(r => r.path === '/api/orders').data.comment.length, 500);
  }
  console.log('PASS all ID formats survive empty/edited comments; stale heading replaced; API length enforced without truncation');
  {
    let delivered = false, accepting = true, offline = false;
    const f = fixture({fetch:({path}) => path === '/api/health' ? {accepting_uploads:accepting} : path.endsWith('/status') ? offline ? new Error('Temporary network failure') : {receipt:'FM-TEST-1', status:delivered?'received':'pending', downloaded_to_pc:delivered} : undefined});
    await prepare(f); f.submit(); await flush(); await f.tick(40000);
    assert.doesNotMatch(f.api.getState().status, /доставлена на компьютер/);
    delivered = true; accepting = false; f.click('upload-recheck'); await flush(); await f.tick(5000);
    assert.match(f.api.getState().status, /доставлена на компьютер/);
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1);
    offline = true; f.click('upload-recheck'); await flush(); await f.tick(40000);
    assert.match(f.api.getState().status, /доставлена на компьютер/);
    f.reopen(); await flush(); await f.tick(40000);
    assert.match(f.api.getState().status, /доставлена на компьютер/);
    console.log('PASS late delivery recheck while intake closed; confirmed delivery survives errors/reopen; no duplicate order');
  }
  {
    const f = fixture({endpoint:''}); await flush();
    f.fill('kind', 'id450'); f.fill('format', '4x6');
    f.files([file('client_<img onerror=alert(1)>.pdf')]);
    assert.equal(f.node('upload-file-list').children[0].children[0].textContent, 'client_<img onerror=alert(1)>.pdf');
    f.click('upload-recheck'); assert.equal(f.tabs.length,0,'FM-A02: show warning before leaving');
    assert.equal(f.node('upload-local-box').hidden,false);assert.equal(f.node('upload-local-settings').selected,true);
    assert.match(f.node('upload-local-settings').value,/4×6/);
    f.click('upload-recheck'); const url = new URL(f.tabs[0][0]);
    assert.equal(url.searchParams.get('kind'), 'id450'); assert.equal(url.searchParams.get('format'), '4x6');
    assert.equal(url.hash, '#send-files'); assert.equal(f.requests.length, 0); assert.equal(f.node('upload-submit').disabled, true);
    f.node('upload-recheck').dataset.formUrl = 'https://attacker.test/#send-files'; f.click('upload-recheck'); assert.equal(f.tabs.length, 1);
    console.log('PASS public API disabled, safe filenames, allowlisted LAN context');
  }
  {
    const print={values:{color:'color',sides:'duplex',copies:3,pages:'1,3-5',scale:'actual'},summary:'Цветность: Цветная · Стороны: Двусторонняя · Страницы: 1,3-5 · Масштаб: 100% · Экземпляров каждого документа: 3'};
    const f=fixture({endpoint:'',print});await flush();
    f.fill('kind','documents');f.fill('name','FM_TEST_NE_SEND');f.fill('phone','PRIVATE_TEST');f.fill('comment','PRIVATE_NOTE');f.fill('consent',true);f.files([file('PRIVATE_FILE.pdf')]);
    f.click('upload-recheck');assert.equal(f.tabs.length,0);assert.equal(f.node('upload-local-settings').value,'Печать документов\n'+print.summary+'\nPRIVATE_NOTE');
    f.click('upload-local-copy');await flush();assert.deepEqual(f.copies,['Печать документов\n'+print.summary+'\nPRIVATE_NOTE']);
    f.fill('comment','PRIVATE_NOTE_2');assert.equal(f.node('upload-local-box').hidden,true);
    f.click('upload-recheck');assert.equal(f.tabs.length,0,'Changed fields require review again');f.click('upload-recheck');
    assert.equal(f.tabs.length,1);const url=new URL(f.tabs[0][0]);assert.deepEqual([...url.searchParams],[['kind','documents']]);assert.equal(url.hash,'#send-files');
    assert.equal(f.node('upload-name').value,'FM_TEST_NE_SEND');assert.equal(f.node('upload-file-list').children.length,1);assert.equal(f.requests.length,0);
    assert.doesNotMatch(f.tabs[0][0],/PRIVATE_|FM_TEST_NE_SEND/,'No contact, free text or filename in URL');
    assert.doesNotMatch(f.copies.join(''),/PRIVATE_TEST|PRIVATE_FILE|FM_TEST_NE_SEND/,'Copy contains settings and wishes, without contact or filenames');
    print.error='Укажите страницы в виде 1,3–5.';f.click('upload-recheck');assert.equal(f.tabs.length,1);assert.match(f.api.getState().status,/Укажите страницы/);
    const denied=fixture({endpoint:'',clipboardDenied:true});denied.click('upload-recheck');denied.click('upload-local-copy');await flush();assert.match(denied.api.getState().status,/вручную/);assert.equal(denied.node('upload-local-settings').selected,true);assert.equal(denied.tabs.length,0);
    const html=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');
    assert.match(html,/<textarea id="upload-local-settings" readonly[^>]*aria-describedby="upload-local-warning"/);
    assert.ok(html.indexOf('id="upload-local-warning"')<html.indexOf('id="upload-recheck"'));
    assert.match(html,/Остальные настройки скопируйте и укажите заново/);assert.match(html,/Если в AGFA уже есть заказ, он останется/);
    assert.doesNotMatch(html,/собственной корзины|Прикрепить исходное фото здесь/);
    console.log('PASS FM-A02/06: pre-navigation review, manual settings copy, invalidation, clipboard fallback, no PII/filename URL, source state retained and current FAQ');
  }
  {
    const f = fixture({fetch:({path}) => path.endsWith('/status') ? {receipt:'FM-TEST-1', status:'received', downloaded_to_pc:true} : undefined});
    await prepare(f, [file('нейтральный.jpg'), file('документ.pdf'), file('large.jpg', 25 * 1024 * 1024)]);
    f.submit(); f.submit(); await flush();
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1); assert.equal(f.puts.length, 3);
    assert.equal(f.api.getState().received, true); assert.match(f.api.getState().status, /принята сервером/);
    assert.doesNotMatch(f.api.getState().status, /доставлена на компьютер/);
    f.reopen(); await flush(); assert.equal(f.api.getState().receipt, 'FM-TEST-1'); assert.equal(f.node('upload-file-list').children.length, 3);
    assert.equal(f.node('upload-submit').disabled, true);
    await f.tick(5000); assert.match(f.api.getState().status, /доставлена на компьютер/);
    assert.equal(f.api.newOrder(), true); assert.equal(f.api.getState().received, false); assert.equal(f.node('upload-file-list').children.length, 0);
    console.log('PASS duplicate click blocked, 25 MiB accepted, receipt restored, delivery separately confirmed');
  }
  {
    const f = fixture({put:(record, count) => count === 2 ? HANG : undefined}); await prepare(f);
    f.submit(); await flush(); assert.equal(f.puts.length, 2); assert.equal(f.beforeUnload(), true);
    f.reopen(); await flush(); assert.equal(f.node('upload-files').disabled, true); assert.equal(f.api.getState().sending, true);
    f.api.cancel(); await flush(); assert.equal(f.puts[1].xhr.aborted, true); assert.equal(f.api.getState().received, false); assert.equal(f.beforeUnload(), false);
    f.submit(); await flush();
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1);
    assert.equal(f.puts.filter(r => r.path.endsWith('/file-0')).length, 1); assert.equal(f.puts.filter(r => r.path.endsWith('/file-1')).length, 2);
    assert.equal(f.api.getState().received, true); f.api.newOrder();
    console.log('PASS cancellation aborts XHR, preserves draft and resumes only unfinished files');
  }
  {
    const f = fixture({fetch:({path, createCount}) => path === '/api/orders' && createCount === 1 ? HANG : undefined}); await prepare(f);
    f.submit(); await flush(); f.api.cancel(); await flush(); assert.equal(f.requests.find(r => r.path === '/api/orders').aborted, true);
    assert.equal(f.api.getState().received, false); f.submit(); await flush();
    const creates = f.requests.filter(r => r.path === '/api/orders'); assert.equal(creates.length, 2); assert.equal(creates[0].data.request_key, creates[1].data.request_key);
    assert.equal(f.api.getState().received, true); f.api.newOrder();
    console.log('PASS ambiguous create retries the same idempotency key');
  }
  {
    const f = fixture({fetch:({path}) => path.endsWith('/submit') ? new Error('Response lost after server acceptance') : path.endsWith('/status') ? {receipt:'FM-TEST-1', status:'pending', downloaded_to_pc:false} : undefined}); await prepare(f);
    f.submit(); await flush(); assert.equal(f.api.getState().pending, true); assert.equal(f.api.getState().received, false);
    assert.equal(f.api.newOrder(), false); assert.equal(f.node('upload-files').disabled, true);
    f.submit(); await flush(); assert.equal(f.api.getState().received, true); assert.doesNotMatch(f.api.getState().status, /доставлена на компьютер/);
    assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1); assert.equal(f.requests.filter(r => r.path.endsWith('/submit')).length, 1); assert.equal(f.puts.length, 2);
    f.api.newOrder(); assert.equal(f.timers.size, 0);
    console.log('PASS actual pending status resolves ambiguous submit as server receipt, never PC delivery');
  }
  {
    const f = fixture({fetch:({path}) => path.endsWith('/submit') ? new Error('Submit result unknown') : path.endsWith('/status') ? {receipt:'FM-WRONG-RECEIPT', status:'pending', downloaded_to_pc:false} : undefined}); await prepare(f);
    f.submit(); await flush(); await f.tick(5000);
    assert.equal(f.api.getState().received, false); assert.equal(f.api.getState().receipt, 'FM-TEST-1');
    assert.equal(f.api.newOrder(), false); assert.doesNotMatch(f.api.getState().status, /принята сервером/);
    console.log('PASS pending status with another receipt cannot confirm the current order');
  }
  {
    const f = fixture({fetch:({path, submitCount}) => path.endsWith('/submit') && submitCount === 1 ? HANG : undefined}); await prepare(f);
    f.submit(); await flush(); f.api.cancel(); await flush();
    assert.equal(f.requests.find(r => r.path.endsWith('/submit')).aborted, true);
    assert.match(f.api.getState().status, /сервер уже мог принять/i); assert.equal(f.api.newOrder(), false);
    f.submit(); await flush(); assert.equal(f.api.getState().received, true); assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 1); assert.equal(f.puts.length, 2);
    f.api.newOrder();
    console.log('PASS cancellation during submit never claims server deletion and retries same order');
  }
  {
    const f = fixture({fetch:({path}) => path.endsWith('/status') ? HANG : undefined}); await prepare(f);
    f.submit(); await flush(); await f.tick(5000);
    const statusRequest = f.requests.find(r => r.path.endsWith('/status')); assert.ok(statusRequest);
    assert.equal(f.api.newOrder(), true); await flush();
    assert.equal(statusRequest.aborted, true); assert.equal(f.timers.size, 0);
    assert.equal(f.api.getState().received, false); assert.match(f.api.getState().status, /Выберите файлы для новой/);
    console.log('PASS new draft cancels old polling without stale timers or receipt overwrites');
  }
  {
    const f = fixture(); await prepare(f, [file('too-large.jpg', 25 * 1024 * 1024 + 1)]);
    f.submit(); await flush(); assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 0); assert.match(f.api.getState().status, /не больше 25 МБ/);
    f.api.newOrder(); f.files([file('file.exe')]); f.submit(); await flush(); assert.match(f.api.getState().status, /Неподдерживаемый формат/);
    f.api.newOrder(); f.files(Array.from({length:11}, (_, i) => file(i + '.pdf'))); f.submit(); await flush(); assert.match(f.api.getState().status, /Не более 10/);
    f.api.newOrder(); f.files(Array.from({length:5}, (_, i) => file(i + '.jpg', 25 * 1024 * 1024))); f.submit(); await flush(); assert.match(f.api.getState().status, /100 МБ/);
    console.log('PASS file type, count, per-file and aggregate size limits');
  }
  {
    const f = fixture({fetch:({path}) => path === '/api/health' ? {accepting_uploads:false} : undefined}); await prepare(f);
    f.submit(); await flush(); assert.equal(f.requests.filter(r => r.path === '/api/orders').length, 0);
    f.click('upload-recheck'); await flush(); assert.equal(f.tabs.length, 0); assert.equal(f.requests.filter(r => r.path === '/api/health').length, 2);
    assert.equal(f.node('upload-submit').disabled, true);
    console.log('PASS closed receiver never enables upload; recheck uses the configured API');
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
