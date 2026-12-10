/* A05/A06: actual shared catalogue and Smart Order model, offline and without files. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = name => fs.readFileSync(path.join(root, name), 'utf8');
const items = JSON.parse(read('assets/mug-catalog.json')).items;
const before = JSON.stringify(items);
const gifts = [...read('souvenirs.html').matchAll(/name="gift"[^>]*value="([^"]+)"/g)].map(m => m[1]);
const legacy = require('../assets/mugs.js');
const shared = require('../assets/mug-product.js');
const canonical = 'https://screamble123h.github.io/fotomag-print-hub/';
function environment(url = canonical + 'assets/smart-order/index.html') {
  const context = {URL, location: new URL(url)};
  context.window = context;
  vm.createContext(context);
  for (const name of ['assets/mug-product.js', 'assets/smart-order/prices.js', 'assets/smart-order/model.js']) {
    vm.runInContext(read(name), context, {filename: name});
  }
  context.FMPro.setCatalog(items, gifts);
  return context;
}
const context = environment();
const M = context.FMPro;
const key = product => product.sku || 'classic';
const row = (product, copies = 3, notes = 'Подарок — фото с двух сторон') => ({
  id: 1, service: 'mugs', cfg: M.config({...M.def(), sku: key(product), copies, notes}),
  fileCount: 0, fileCopies: [], files: [], hadNotes: false
});
const specialColors = new Map([
  ['classic', 'белая'], ['14000', 'белая / желтая'], ['14001', 'белая / красная'],
  ['21370', 'белая / белая'], ['21371', 'белая / голубая'],
  ['21374', 'белая / розовая'], ['21376', 'белая / черная'],
  ['10731', 'Цвет уточняется'], ['1365', 'Цвет уточняется'], ['2396', 'Цвет уточняется']
]);
const expectedColor = product => specialColors.get(key(product)) || product.color;
const passed = [];
function test(name, fn) { fn(); passed.push(name); }

test('Both product surfaces use the same exported search, colour and URL functions', () => {
  assert.equal(legacy.matchesProduct, shared.matchesProduct);
  assert.equal(legacy.color, shared.productColor);
  assert.equal(legacy.productURL, shared.productURL);
  assert.equal(M.matchesProduct, context.FMMugProduct.matchesProduct);
  assert.equal(M.productColor, context.FMMugProduct.productColor);
  assert.equal(M.productURL, context.FMMugProduct.productURL);
});

test('Search ignores case, ё/е, outer and repeated spaces; terms span all four source fields', () => {
  const search = query => items.filter(product => M.matchesProduct(product, query)).map(key);
  assert.equal(search('зелёный').length, 16);
  assert.deepEqual(search('зелёный'), search('зеленый'));
  assert.deepEqual(search('  ЗЕЛЁНЫЙ  '), search('зеленый'));
  assert.deepEqual(search('Stackable 21371'), ['21371']);
  assert.deepEqual(search('  sTaCkAbLe    21371  '), ['21371']);
  assert.deepEqual(search('classic'), ['classic']); // Stable key of the existing unnumbered product.
  assert.deepEqual(search('  Stackable  голубой\t21371  '), ['21371']);
  assert.deepEqual(search('несуществующая модель'), []);
  assert.equal(search('   ').length, 139);
  const queries = ['зелёный', 'зеленый', 'ярко-синий', 'фиолетовый', 'Stackable 21371', '  Stackable    21371  ', '', 'неизвестный артикул'];
  for (const product of items) {
    const query = [product.name, product.series, product.color, product.sku].filter(Boolean).join('   ');
    assert.ok(search(query).includes(key(product)), 'A product must match its combined source fields: ' + key(product));
    queries.push(query);
  }
  for (const query of queries) {
    assert.deepEqual(search(query), items.filter(product => legacy.matchesProduct(product, query)).map(key), query);
  }
});

test('All 139 Smart Order requests retain product identity, quantity, price, link and wishes', () => {
  for (const product of items) {
    const sku = key(product), r = row(product), text = M.orderText([r]), quote = M.quote(r);
    for (const required of [
      'Товар: ' + product.name, 'Серия: ' + product.series, 'Цвет / вариант: ' + expectedColor(product),
      'Артикул: ' + (product.sku || 'Без артикула'), 'Количество: 3 шт.',
      'Ссылка на товар: ' + canonical + 'mugs.html?sku=' + sku,
      'Пожелания: Подарок — фото с двух сторон'
    ]) assert.ok(text.includes(required), sku + ': missing ' + required);
    assert.ok(quote.detail.includes(expectedColor(product)), sku + ': cart colour must match request');
    assert.equal(quote.units, 3);
    if (product.price === null) {
      assert.equal(quote.known, 0);
      assert.equal(quote.unknown, true);
      assert.ok(text.includes('Стоимость за штуку: Цену уточним'));
      assert.ok(text.includes('Предварительно: Цену уточним'));
      assert.ok(!text.includes('Предварительно: 0 ₽'));
      assert.ok(!text.includes('Розничная цена за штуку: 0 ₽'));
    } else {
      assert.equal(quote.known, product.price * 3);
      assert.equal(quote.unknown, false);
      assert.ok(text.includes('Розничная цена за штуку: ' + product.price + ' ₽'));
      assert.ok(text.includes('Предварительно: ' + product.price * 3 + ' ₽'));
    }
  }
});

test('Six Stackable variants and three empty source colours match the old catalogue', () => {
  assert.equal(items.filter(product => product.series === 'Stackable').length, 6);
  assert.deepEqual(items.filter(product => product.color === '').map(key).sort(), ['10731', '1365', '2396']);
  for (const product of items) {
    assert.equal(M.productColor(product), expectedColor(product), key(product));
    assert.equal(M.productColor(product), legacy.color(product), key(product));
  }
  for (const sku of ['1365', '2396']) {
    assert.doesNotMatch(M.orderText([row(M.item(sku))]), /фиолетов|розов/i);
  }
});

test('Canonical SKU links contain no old filters, hash, wishes or preview/LAN host', () => {
  const base = canonical + 'mugs.html?group=old&step=4&comment=PRIVATE_NOTE#old';
  for (const product of items) {
    const expected = canonical + 'mugs.html?sku=' + key(product);
    assert.equal(M.productURL(product), expected);
    assert.equal(M.productURL(product, base), expected);
    assert.equal(legacy.productURL(product, base), expected);
    const url = new URL(M.productURL(product));
    assert.deepEqual([...url.searchParams], [['sku', key(product)]]);
    assert.equal(url.hash, '');
  }
  for (const url of [
    'https://fotomag-izhevsk.dynv6.net:8443/assets/smart-order/index.html?old=1#old',
    'https://preview.example.invalid/example/assets/smart-order/index.html?old=1#old'
  ]) {
    const other = environment(url).FMPro;
    assert.ok(other.orderText([row(other.item('21371'))]).includes(canonical + 'mugs.html?sku=21371'));
  }
});

test('Draft restore keeps SKU, selected colour and price; removed wishes remain explicit', () => {
  const original = row(M.item('21371'));
  const draft = JSON.stringify(M.draft([original]));
  assert.ok(!draft.includes(original.cfg.notes));
  const restored = M.restore(draft);
  const text = M.orderText(restored);
  assert.ok(text.includes('Цвет / вариант: белая / голубая'));
  assert.ok(text.includes('Артикул: 21371'));
  assert.ok(text.includes('Розничная цена за штуку: 850 ₽'));
  assert.ok(text.includes('Пожелания надо восстановить'));
  assert.ok(!text.includes(original.cfg.notes));
});

test('Approved inventory, photos and retail prices are unchanged', () => {
  assert.equal(items.length, 139);
  assert.equal(new Set(items.map(key)).size, 139);
  assert.equal(new Set(items.map(product => product.series)).size, 31);
  assert.equal(items.filter(product => product.image).length, 138);
  assert.equal(M.item('classic').price, 650);
  assert.equal(M.item('classic').image, null);
  assert.equal(M.item('10335').price, 1250);
  assert.equal(items.filter(product => product.price === 850).length, 97);
  assert.equal(items.filter(product => product.price === null).length, 40);
  assert.equal(JSON.stringify(items), before, 'Shared presentation helpers must not edit the source records');
});

console.log(JSON.stringify({status: 'PASS', count: passed.length, products: 139, tests: passed, scope: 'Offline shared catalogue/Smart Order model; no production delivery'}, null, 2));
