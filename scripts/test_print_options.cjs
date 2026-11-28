const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const els = new Map();
const document = { addEventListener() {}, getElementById: id => els.get(id) };
const context = { document, window: {} };
vm.runInNewContext(fs.readFileSync(require.resolve('../assets/print-options.js'), 'utf8'), context);
const api = context.window.FotoMagPrintOptions;
const plain = v => JSON.parse(JSON.stringify(v));
assert.deepEqual(plain(api.sanitize('documents', {pages: '1, 3 – 5', copies: 2, paper: 'matte', name: 'test'})), {pages: '1,3-5', copies: 2});
for (const pages of ['1,0', '7-1', '10000', '1-2-5', '1,,2', {}, [], null]) {
  assert.deepEqual(plain(api.sanitize('documents', {pages})), {});
}
for (const copies of ['0', true, false, [2], '1.9', 1000]) {
  assert.deepEqual(plain(api.sanitize('photos', {copies})), {});
}
for (const kind of ['photos', 'documents', 'id450']) {
  assert.deepEqual(plain(api.read(kind)), {values: {}, summary: ''});
}
els.set('print-photos-paper', {value: 'glossy'});
els.set('print-photos-copies', {value: '2'});
els.set('print-documents-color', {value: 'mono'});
els.set('print-documents-pages', {value: '2-6'});
const photos = plain(api.read('photos'));
assert.deepEqual(photos.values, {paper: 'glossy', copies: 2});
assert.match(photos.summary, /Глянцевая/);
assert.match(photos.summary, /каждого фото: 2/);
assert.deepEqual(plain(api.read('documents')).values, {color: 'mono', pages: '2-6'});
els.set('print-documents-pages', {value: '5–1'});
assert.match(api.read('documents').error, /страницы/);
els.set('print-photos-copies', {value: '', validity: {badInput: true}});
assert.match(api.read('photos').error, /экземпляров/);
const rendered = [];
const item = {querySelector: () => ({textContent: 'Фото 1.jpg'}), append: (...nodes) => rendered.push(...nodes)};
document.createElement = () => ({dataset: {}, setAttribute(key, value) { this[key] = value; }});
document.querySelectorAll = () => rendered.filter(node => node.type === 'button');
api.decorateFiles({children: [item]}, ['Передано 50%']);
assert.equal(rendered[0].textContent, 'Передано 50%');
assert.equal(rendered[1].dataset.removeUpload, '0');
assert.equal(rendered[1]['aria-label'], 'Удалить Фото 1.jpg');
api.lock(true); assert.equal(rendered[1].disabled, true);
api.lock(false); assert.equal(rendered[1].disabled, false);
console.log('PASS optional print preferences, kind separation, summaries and page/copy limits');
