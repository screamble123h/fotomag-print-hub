'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const root = path.join(__dirname, '..', 'assets');
const html = fs.readFileSync(path.join(root,'map-contact.html'),'utf8');
const code = fs.readFileSync(path.join(root,'map-contact.js'),'utf8');
const links = [...html.matchAll(/<a id="(\w+)" href="([^"]+)"/g)];
assert.deepEqual(links.map(m=>m[1]),['max','tg','vk','mail']);
assert.deepEqual(links.map(m=>m[2]),['https://max.ru/u/f9LHodD0cOJ4xQH5eXwmG7FE-sm42CyZd4DzqF_2BbIDG9GFNtKI4fbc5LU','https://t.me/Gug18aa','https://vk.com/write103477713','mailto:kodakprint@yandex.ru']);
assert.match(html,/connect-src 'none'/);
assert.doesNotMatch(html+code,/WhatsApp|wa\.me/i);
assert.doesNotMatch(html,/<iframe|<form|\sonclick=|http-equiv="refresh"/i);
assert.doesNotMatch(code,/innerHTML|eval\(|fetch\(|window\.open|location\.(?:assign|replace)|document\.cookie/);
function page(search){
  const nodes = Object.fromEntries(['service','max','tg','vk','mail','draft','copy-tools','copy','status','portrait-order'].map(x=>[x,{addEventListener(){}}]));
  nodes.max.href = links[0][2];
  nodes.vk.href = links[2][2];
  const location={search};
  nodes.location=location;
  vm.runInNewContext(code,{URLSearchParams,encodeURIComponent,location,document:{getElementById:id=>nodes[id]}});
  return nodes;
}
for(const src of ['2gis','yandex']){
  for(const service of ['Фото на документы','Печать фотографий 10×15','Печать документов А4/А3','Ламинирование','Брошюровка','Реставрация фото','Кружки и сувениры','Термопереплёт','Новая услуга № 1']){
    const n=page('?source='+src+'&service='+encodeURIComponent(service));
    if(src==='2gis' && service==='Фото на документы'){
      assert.equal(n.location.href,'../index.html?source=2gis#order450');
      continue;
    }
    assert.equal(n.location.href,undefined);
    assert.equal(n.service.textContent,service);
    assert.ok(n.draft.value.includes(service));
    assert.ok(n.draft.value.includes(src==='2gis'?'2ГИС':'Яндекс Карты'));
    assert.equal(n.max.href,links[0][2]);
    for(const id of ['tg']){
      const u=new URL(n[id].href);
      assert.equal(u.searchParams.get('text'),n.draft.value);
    }
    assert.equal(new URL(n.mail.href).searchParams.get('body'),n.draft.value);
    assert.equal(n.vk.href,'https://vk.com/write103477713');
  }
}
for(const value of ['<script>alert(1)</script>','x\ny','x'.repeat(121),'']){
  const n=page('?service='+encodeURIComponent(value)+'&source=https%3A%2F%2Fevil.example');
  assert.equal(n.service.textContent,'Услуги FotoMag');
  assert.ok(!n.draft.value.includes('evil.example'));
  assert.equal(n.max.href,links[0][2]);
}
assert.equal(page('?source=2gis')['portrait-order'].hidden,false);
console.log('PASS map-contact: four fixed personal destinations, 18 service/source combinations, unsafe input fallback; no real messages.');
