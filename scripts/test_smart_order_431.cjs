/* Regression checks for Smart Order 4.3.1. No browser, API or customer files. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const source = name => fs.readFileSync(path.join(root, 'assets/smart-order', name), 'utf8');
const plain = value => JSON.parse(JSON.stringify(value));
const catalog = JSON.parse(fs.readFileSync(path.join(root, 'assets/mug-catalog.json'), 'utf8')).items;
const gifts = [...fs.readFileSync(path.join(root, 'souvenirs.html'), 'utf8').matchAll(/name="gift"[^>]*value="([^"]+)"/g)].map(m => m[1]);
assert.equal(gifts.length, 28, 'Fixture must use all real souvenir directions');
const publicPage = 'https://screamble123h.github.io/fotomag-print-hub/assets/smart-order/index.html';
const lanPage = 'https://fotomag-izhevsk.dynv6.net:8443/assets/smart-order/index.html';
function environment(url = publicPage) {
  const context = {URL, console, location: new URL(url)};
  context.window = context;
  context.history = {replaceState(_state, _title, destination) { context.location = new URL(destination, context.location); }};
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(root, 'assets/mug-product.js'), 'utf8'), context, {filename: 'mug-product.js'});
  for (const name of ['prices.js', 'bridge.js', 'model.js', 'transfer.js']) vm.runInContext(source(name), context, {filename: name});
  context.FMPro.setCatalog(plain(catalog), gifts);
  return context;
}
const context = environment();
const M = context.FMPro;
function row(service, cfg = {}, count = 1, id = 1) {
  return {id, service, cfg: {...M.def(), ...cfg}, fileCount: count, fileCopies: [], files: [], hadNotes: false};
}
const passed = [];
function test(name, fn) { fn(); passed.push(name); }

test('Low resolution ID photos need a new source, not a smaller document', () => {
  const small = {w: 90, h: 115};
  for (const idFormat of Object.keys(M.idFormats)) {
    const cfg = {...M.def(), idFormat};
    const warning = M.quality(small, 'id', cfg);
    assert.equal(warning.severity, 'warn');
    assert.match(warning.text, /Переснимите фото/);
    assert.doesNotMatch(warning.text, /меньший формат/);
    assert.doesNotMatch(M.quality({w: 900, h: 1200}, 'id', cfg).text, /Переснимите/);
    assert.equal(cfg.idFormat, idFormat);
  }
  assert.match(M.quality(small, 'photos', M.def()).text, /меньший формат/);
});

test('New mug is unselected; no implicit expensive/default SKU', () => {
  assert.equal(M.def().sku, '');
  assert.equal(M.item(''), undefined);
  assert.equal(M.item('missing'), undefined);
  assert.equal(M.config(M.def()).sku, '');
  assert.throws(() => M.quote(row('mugs')), /[Аа]ртикул|[Вв]ыберите|[Мм]одель|[Кк]руж/);
  assert.throws(() => M.config({...M.def(), sku: 'not-in-catalog'}));
  assert.equal(M.quote(row('mugs', {sku: 'classic'})).known, 650);
  assert.equal(M.quote(row('mugs', {sku: '10335'})).known, 1250);
});

test('All ID formats preserve the approved 450 ruble kit', () => {
  for (const [format, count, mm] of [['35x45', 8, [35, 45]], ['3x4', 6, [30, 40]], ['4x6', 4, [40, 60]]]) {
    assert.equal(M.idFormats[format][1], count);
    assert.deepEqual(plain(M.idFormats[format][2]), mm);
    const r = row('id', {idFormat: format});
    assert.equal(M.quote(r).known, 450);
    assert.equal(context.FotoMagSmartBridge.plan([r]).fields.format, format);
    const parsed = context.FMTransfer.unpack(new URL(context.FMTransfer.makeURL([r])).hash);
    assert.equal(parsed.result.fields.format, format);
    assert.equal(parsed.result.known, 450);
  }
});

test('Known cart total is 1800; unknown price is not free', () => {
  const cart = [row('photos', {copies: 5}, 4, 1), row('mugs', {sku: 'classic'}, 0, 2), row('id', {}, 1, 3)];
  assert.equal(M.quote(cart[0]).known, 700);
  assert.deepEqual(plain(M.totals(cart)), {known: 1800, unknown: false, units: 22});
  const unknown = catalog.find(item => item.price === null);
  assert.ok(unknown);
  cart.push(row('mugs', {sku: M.skuKey(unknown)}, 0, 4));
  assert.equal(M.totals(cart).known, 1800);
  assert.equal(M.totals(cart).unknown, true);
  assert.match(M.orderText(cart), /Цену уточним/);
  assert.match(M.orderText(cart), /позиции к уточнению/);
  const onlyUnknown=M.orderText([row('documents')]);
  assert.match(onlyUnknown,/Предварительно: Цену уточним/);
  assert.doesNotMatch(onlyUnknown,/Предварительно: 0 ₽/);
  assert.equal(context.FotoMagSmartBridge.plan(cart).mode, 'human');
});

test('Individual copies survive draft restore; no names, notes or bytes persist', () => {
  const r = row('photos', {copies: 3, individual: true, notes: 'PRIVATE_NOTES_431'}, 3);
  r.fileCopies = [1, 3, 5];
  r.files = [{file: {name: 'PRIVATE_FILENAME_431.jpg'}, bytes: 'PRIVATE_BYTES_431', url: 'blob:PRIVATE_431'}];
  const saved = JSON.stringify(M.draft([r]));
  for (const secret of ['PRIVATE_NOTES_431', 'PRIVATE_FILENAME_431', 'PRIVATE_BYTES_431', 'blob:PRIVATE_431']) assert.ok(!saved.includes(secret));
  const restored = M.restore(saved)[0];
  assert.deepEqual(plain(restored.fileCopies), [1, 3, 5]);
  assert.equal(restored.fileCount, 3);
  assert.equal(restored.files.length, 0);
  assert.equal(restored.cfg.notes, '');
  assert.equal(restored.hadNotes, true);
  assert.equal(M.quote(restored).known, 315);
  assert.equal(context.FotoMagSmartBridge.plan([restored]).mode, 'human');
  const bad = JSON.parse(saved);
  bad.rows[0].fileCopies = [1, 3];
  assert.throws(() => M.restore(JSON.stringify(bad)));
});

test('Blank active mug may restore; blank cart item must never restore', () => {
  const pending = {version: 2, rows: [row('mugs', {}, 0)]};
  assert.equal(M.restore(JSON.stringify(pending), true)[0].cfg.sku, '');
  assert.throws(() => M.restore(JSON.stringify(pending)));
  const savedMug = row('mugs', {sku: '10335'}, 0);
  assert.equal(M.restore(JSON.stringify(M.draft([savedMug])))[0].cfg.sku, '10335');
});

test('Catalog inventory, real images and unknown prices are preserved', () => {
  assert.equal(catalog.length, 139);
  assert.equal(new Set(catalog.map(M.skuKey)).size, 139);
  assert.equal(new Set(catalog.map(x => x.series)).size, 31);
  assert.equal(catalog.filter(x => x.image).length, 138);
  assert.equal(catalog.filter(x => x.price === null).length, 40);
  assert.equal(catalog.find(x => x.sku === null).image, null);
  for (const x of catalog.filter(x => x.image)) {
    assert.equal(x.image, `assets/mugs/${x.sku}.webp`);
    assert.ok(fs.existsSync(path.join(root, x.image)));
  }
});

test('Draft corruption and invalid quantities are rejected', () => {
  for (const copies of [0, -1, 1.5, 1000, '2', true, null]) assert.throws(() => M.config({...M.def(), copies}));
  for (const pages of ['0', '6-2', '1,,3', '<img>', '1-99999']) assert.throws(() => M.config({...M.def(), pages}));
  const r = row('id');
  const duplicate = M.draft([r, r]);
  assert.throws(() => M.restore(JSON.stringify(duplicate)));
  assert.throws(() => M.restore('{broken'));
});

test('Unsupported production parameters and wishes use the human route', () => {
  const invalid = [row('documents', {docFormat: 'A3'}), row('documents', {lam: 1}), row('photos', {individual: true}), row('id', {copies: 2}), row('photos', {notes: 'PRIVATE_NOTE'})];
  for (const r of invalid) {
    assert.equal(context.FotoMagSmartBridge.plan([r]).mode, 'human');
    assert.throws(() => context.FMTransfer.makeURL([r]));
  }
});

test('Constructor: requested sides, sheets and unconfirmed photo formats', () => {
  const d=row('documents',{pages:'1,3-5,4',sides:'Двусторонняя',copies:3},2);
  assert.deepEqual(plain(M.documentCounts(d)),{sides:24,sheets:12,verified:false});
  assert.equal(M.quote(d).unknown,true);
  const a=row('documents',{pages:'',sides:'Двусторонняя',copies:2},3);
  assert.equal(M.documentCounts(a),null);
  a.files=[{ext:'png'},{ext:'jpg'},{ext:'png'}];
  assert.deepEqual(plain(M.documentCounts(a)),{sides:6,sheets:6,verified:true});
  for(const format of ['15x21','21x30']){
    const r=row('photos',{format,method:'Сублимационная'},2);
    assert.equal(M.quote(r).unknown,true);
    assert.equal(context.FotoMagSmartBridge.plan([r]).mode,'human');
    assert.match(M.orderText([r]),/Возможность печати уточним/);
  }
});
test('Exact origin handoff rules and non-secret envelope remain intact', () => {
  const photo = row('photos', {paper: 'Матовая', method: 'Сублимационная', framing: 'По формату с обрезкой', copies: 3}, 4);
  const target = new URL(context.FMTransfer.makeURL([photo]));
  assert.equal(target.origin, 'https://fotomag-izhevsk.dynv6.net:8443');
  assert.equal(target.pathname, '/assets/smart-order/receive.html');
  assert.equal(target.search, '');
  const unpacked = context.FMTransfer.unpack(target.hash);
  assert.equal(unpacked.result.known, 660);
  assert.equal(unpacked.result.fields.printOptions.paper, 'matte');
  assert.equal(unpacked.result.fields.printOptions.copies, 3);
  assert.equal(unpacked.result.fileCount, 4);
  for (const url of [publicPage + '?name=private', publicPage.replace('github.io', 'github.io.evil.test'), publicPage.replace('/assets/', '/preview/'), 'http://localhost:8000/assets/smart-order/index.html']) {
    const other = environment(url);
    assert.equal(other.FMTransfer.sourceAllowed(), false);
    assert.throws(() => other.FMTransfer.makeURL([photo]));
  }
  assert.equal(environment(lanPage).FMTransfer.sourceAllowed(), true);
  const envelope = JSON.parse(decodeURIComponent(target.hash.slice('#fm43='.length)));
  envelope.c.phone = 'PRIVATE_PHONE';
  assert.throws(() => context.FMTransfer.unpack('#fm43=' + encodeURIComponent(JSON.stringify(envelope))));
});

test('Easy settings-only handoff does not invent a file count or weaken version 1', () => {
  const r=row('photos',{copies:3},0);
  const target=new URL(context.FMTransfer.makeURL([r],true));
  const result=context.FMTransfer.unpack(target.hash);
  assert.equal(result.row.fileCount,0);
  assert.equal(result.result.known,null);
  assert.equal(result.result.fields.printOptions.copies,3);
  assert.throws(()=>context.FMTransfer.makeURL([r]));
  assert.throws(()=>context.FMTransfer.makeURL([row('documents',{docFormat:'A3'},0)],true));
  assert.throws(()=>context.FMTransfer.makeURL([row('photos',{individual:true},0)],true));
  assert.throws(()=>context.FMTransfer.makeURL([row('photos',{notes:'Private'},0)],true));
  const envelope=JSON.parse(decodeURIComponent(target.hash.slice('#fm43='.length)));
  const unpack=x=>context.FMTransfer.unpack('#fm43='+encodeURIComponent(JSON.stringify(x)));
  assert.throws(()=>unpack({...envelope,v:1}));
  assert.throws(()=>unpack({...envelope,n:2}));
  assert.throws(()=>unpack({...envelope,c:{...envelope.c,phone:'PRIVATE'}}));
});
test('Entry context accepts only the three supported services and known parameters', () => {
  vm.runInContext(source('entry.js'), context, {filename: 'entry.js'});
  const E = context.FMEntry;
  const fragment = data => '#fm431=' + encodeURIComponent(JSON.stringify(data));
  const valid = [
    {v: 1, s: 'id', c: {idFormat: '4x6', copies: 1}},
    {v: 1, s: 'photos', c: {format: '10x15', paper: 'Матовая', method: 'Сублимационная', framing: 'По формату с обрезкой', copies: 3}},
    {v: 1, s: 'documents', c: {docFormat: 'A4', color: 'Цветная', sides: 'Двусторонняя', scale: '100%', pages: '1,3-5', copies: 2}},
    {v: 1, s: 'photos', c: {}}
  ];
  for (const data of valid) {
    const result = E.parse(fragment(data));
    assert.equal(result.service, data.s);
    for (const [k, v] of Object.entries(data.c)) assert.equal(result.cfg[k], v);
    assert.equal(new URL(publicPage + fragment(data)).search, '');
  }
  const bad = [
    {v: 2, s: 'id', c: {}}, {v: 1, s: 'mugs', c: {sku: '10335'}},
    {v: 1, s: 'id', c: {idFormat: 'unknown'}}, {v: 1, s: 'id', c: {copies: '2'}},
    {v: 1, s: 'photos', c: {copies: 0}}, {v: 1, s: 'photos', c: {copies: 1000}},
    {v: 1, s: 'photos', c: {copies: 1.1}}, {v: 1, s: 'photos', c: {paper: '<img>'}},
    {v: 1, s: 'id', c: {paper: 'Матовая'}}, {v: 1, s: 'documents', c: {pages: '9-1'}},
    {v: 1, s: 'photos', c: {phone: 'PRIVATE_PHONE'}}, {v: 1, s: 'photos', c: {notes: 'PRIVATE_NOTE'}},
    {v: 1, s: 'photos', c: {token: 'PRIVATE_TOKEN'}}, {v: 1, s: 'photos', c: {fileName: 'PRIVATE_FILE'}},
    {v: 1, s: 'photos', c: {redirect: 'https://evil.test'}}, {v: 1, s: 'photos', c: [], n: 1},
    {v: 1, s: 'photos', c: {}, n: 1}, {v: 1, s: '__proto__', c: {}}, null
  ];
  for (const value of bad) assert.throws(() => E.parse(fragment(value)), JSON.stringify(value));
  for (const raw of ['{"v":1,"s":"id","s":"photos","c":{}}', '{"v":1,"s":"id","c":{"copies":1,"copies":2}}', '{broken']) {
    assert.throws(() => E.parse('#fm431=' + encodeURIComponent(raw)));
  }
  for (const hash of ['#fm431=%E0%A4%A', '#fm431=' + 'x'.repeat(5000)]) assert.throws(() => E.parse(hash));
  context.location = new URL(publicPage + fragment(valid[0]));
  const consumed = E.consume();
  assert.equal(consumed.service, 'id');
  assert.equal(consumed.cfg.idFormat, '4x6');
  assert.equal(context.location.hash, '');
  assert.equal(E.consume(), null);
  context.location = new URL(publicPage + fragment(bad[0]));
  assert.ok(E.consume().error);
  assert.equal(context.location.hash, '');
});

console.log(JSON.stringify({status: 'PASS', count: passed.length, tests: passed, scope: 'Offline model and handoff regression only; no production delivery'}, null, 2));
