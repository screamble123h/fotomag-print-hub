/* Exercise production catalogue/request logic without a browser or network. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const mug = require('../assets/mugs.js');
const items = JSON.parse(fs.readFileSync(path.join(__dirname, '../assets/mug-catalog.json'), 'utf8')).items;
const base = 'https://screamble123h.github.io/fotomag-print-hub/mugs.html?group=Other&step=4#old';
assert.equal(mug.PAGE, 8);
for (const item of items) {
  const key = item.sku || 'classic';
  const url = new URL(mug.productURL(item, base));
  assert.equal(url.origin, 'https://screamble123h.github.io');
  assert.equal(url.pathname, '/fotomag-print-hub/mugs.html');
  assert.equal(url.searchParams.get('sku'), key);
  assert.equal([...url.searchParams].length, 1, 'shared product links must not carry comments or stale filters');
  assert.equal(url.hash, '');
  const text = mug.orderText(item, 3, '  Подарок — фото с двух сторон  ', base);
  for (const required of [item.series, item.name, mug.color(item), 'Количество: 3 шт.', url.href, 'Пожелания: Подарок — фото с двух сторон']) {
    assert.ok(text.includes(required), `${key}: missing ${required}`);
  }
  if (item.sku) assert.ok(text.includes('Артикул: ' + item.sku));
  if (typeof item.price === 'number') assert.ok(text.includes(`Розничная цена за штуку: ${item.price} ₽`));
  else assert.ok(text.includes('Стоимость уточним перед изготовлением.'));
}
const search = query => items.filter(item => mug.matchesProduct(item, query));
assert.deepEqual(search('  ЗЕЛЁНЫЙ '), search('зеленый'));
assert.ok(search('зеленый').length >= 16);
assert.ok(search('ярко-синий').length >= 10);
assert.ok(search('фиолетовый').some(item => item.sku === '22599'));
assert.deepEqual(search('  Stackable    21371 ').map(item => item.sku), ['21371']);
assert.equal(search('неизвестный артикул').length, 0);
for (const sku of ['1365','2396','10731']) {
  const product = items.find(item => item.sku === sku);
  assert.equal(mug.color(product), 'Цвет уточняется');
  assert.ok(mug.orderText(product, 2, '', base).includes('Цвет / вариант: Цвет уточняется'));
}
const disputed = items.find(item => item.sku === '1365');
assert.doesNotMatch(mug.orderText(disputed, 2, '', base), /фиолетов|розов/i);
assert.doesNotMatch(mug.orderText(disputed, 2, '', base), /Всего:/);
assert.match(mug.orderText(items.find(item => item.sku === '10335'), 3, '', base), /Всего: 3.750 ₽/);
const groups = new Map();
for (const item of items) groups.set(item.series, mug.getGroup(item.series));
assert.equal(groups.get('Цветные 330 мл'), 'Классические и цветные');
assert.equal(groups.get('Высокие цветные 420 мл'), 'Классические и цветные');
assert.equal(groups.get('Stackable'), 'Классические и цветные');
assert.equal(groups.get('Латте'), 'Конусные');
assert.equal(groups.get('Хамелеон латте'), 'Хамелеоны');
assert.equal(groups.get('Молочник'), 'Молочники');
assert.equal([...groups.values()].filter(group => group === 'Термокружки').length, 0,
  'No current source model is certified as a thermomug; the UI must show an empty category.');
for (const value of [1,100,'1','100']) assert.equal(mug.quantity(value),Number(value));
for (const value of [1.9,-4,999,'','invalid','1.5','101','0','1e2',null,[],[1],true]) {
  assert.equal(mug.quantity(value),null, 'FM-A07: invalid quantity must not be clamped');
  assert.equal(mug.orderText(items[0],value,'',base),'', 'No prepared order for invalid quantity');
}
const classic = items.find(item => !item.sku);
const milk = items.find(item => item.sku === '10335');
assert.equal(classic.price, 650);
assert.equal(milk.price, 1250);
assert.equal(items.filter(item => typeof item.price === 'number').length, 99);
assert.equal(items.filter(item => item.price === 850).length, 97);
assert.equal(items.filter(item => item.price == null).length, 40);
assert.match(mug.orderText(items.find(item => item.sku === '21371'), 2, '', base), /Всего: 1.700 ₽/);
assert.match(mug.orderText(disputed, 1, '', base), /Стоимость уточним/);
assert.ok(mug.orderText(classic, 2, '', base).includes('?sku=classic'));
assert.ok(!mug.orderText(milk, 2, '', base).includes('Пожелания:'));
assert.equal(mug.orderText(null, 1, '', base), '');
console.log('PASS mug request contract: all 139 SKU/title/colour/quantity/price/product links; corrected groups; integer quantities.');
