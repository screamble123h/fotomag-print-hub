/* Targeted 4.3.3 regression tests. No browser, network, real orders or customer files.
   A minimal DOM double exercises real UI handlers; browser acceptance is separate.
   The production Git object must be present (CI fetches it for upgrade checks). */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const {webcrypto} = require('node:crypto');
const ROOT = path.resolve(__dirname, '..');
const OLD = '831a0cc16ae3611349d44f9b54ffed87d3bc38d3';
const read = (file, old = false) => old
  ? execFileSync('git', ['show', OLD + ':' + file], {cwd:ROOT, encoding:'utf8'})
  : fs.readFileSync(path.join(ROOT, file), 'utf8');
const catalog = JSON.parse(read('assets/mug-catalog.json')).items;
const gifts = [...read('souvenirs.html').matchAll(/name="gift"[^>]*value="([^"]+)"/g)].map(m=>m[1]);
const plain = x => JSON.parse(JSON.stringify(x));
const KEY = 'fotomag.smart.pro.42', PENDING = KEY + '.mug', MiB = 1024 * 1024;
const PRIVATE = 'FM_TEST_PRIVATE_WISH_DO_NOT_PRINT';
const FILE_NAME = 'FM_TEST_NE_PRINT_433.jpg';
const storage = (map = new Map()) => ({map, getItem:k=>map.get(k)??null,
  setItem:(k,v)=>map.set(k,String(v)), removeItem:k=>map.delete(k)});
const neutral = (name = FILE_NAME, size = 1024) => ({name, size});
const analyzed = file => ({file, size:file.size, ext:'jpg', url:'', w:0, h:0, hash:'', bad:false, manual:false});
const flush = async () => {for(let n=0;n<40;n++)await Promise.resolve()};

async function fixture({old = false, store = storage(), analyze} = {}) {
  const events = {}, windowEvents = {}, nodes = new Map();
  class Element {
    constructor(id=''){this.id=id;this.dataset={};this.innerHTML='';this.textContent='';this.hidden=false;this.disabled=false;this.children=[];this.attributes={};
      const classes=new Set();
      this.classList={contains:k=>classes.has(k),toggle:(k,force)=>{const on=force===undefined?!classes.has(k):Boolean(force);if(on)classes.add(k);else classes.delete(k);return on}};
    }
    setAttribute(k,v){this.attributes[k]=v} before(){} contains(){return false}
    querySelector(){return null} querySelectorAll(){return []}
    insertAdjacentHTML(_where,s){this.innerHTML=s+this.innerHTML}
    append(...children){this.children.push(...children)}
  }
  for(const name of ['pro-main','pro-footer'])nodes.set(name,new Element(name));
  let analyzedCount=0;
  const context = {
    URL, URLSearchParams, console, crypto:webcrypto, Uint8Array, TextEncoder,
    location:new URL('https://screamble123h.github.io/fotomag-print-hub/assets/smart-order/index.html'),
    sessionStorage:store, localStorage:storage(), scrollX:0, scrollY:0,
    document:{activeElement:null,querySelector:s=>nodes.get(s.slice(1))??null,getElementById:id=>nodes.get(id)??null,
      createElement:()=>new Element(),addEventListener:(type,fn)=>(events[type]??=[]).push(fn)},
    history:{state:null, replaceState(s){this.state=s}, pushState(s){this.state=s},back(){}},
    addEventListener:(type,fn)=>(windowEvents[type]??=[]).push(fn),removeEventListener(){},
    scrollTo(){},confirm:()=>true,requestAnimationFrame:fn=>fn(),CSS:{escape:x=>x},navigator:{},
    DOMParser:class {parseFromString(){return {querySelectorAll:()=>gifts.map(value=>({value}))}}},
    fetch:async url=>{
      if(url==='../../assets/mug-catalog.json')return {ok:true,json:async()=>({items:plain(catalog)})};
      if(url==='../../souvenirs.html')return {ok:true,text:async()=>''};
      throw Error('Forbidden network path '+url);
    }
  };
  context.window=context;vm.createContext(context);
  vm.runInContext(read('assets/mug-product.js'),context);
  for(const name of ['prices.js','bridge.js','model.js','transfer.js'])
    vm.runInContext(read('assets/smart-order/'+name,old),context,{filename:(old?'4.3/':'candidate/')+name});
  if(!old)vm.runInContext(read('assets/smart-order/entry.js'),context);
  // Only codec/byte IO is doubled: these tests exercise ownership and size accounting.
  context.FMPro={...context.FMPro,analyze:async file=>{analyzedCount++;return analyze?analyze(file):analyzed(file)}};
  let ui=read('assets/smart-order/ui.js',old);
  assert.equal(ui.split('void start();').length,2,'UI startup anchor changed; review the fixture');
  ui=ui.replace('void start();', `window.__test={
    addFiles,editRow,saveRow,remember,params,totalBytes,
    state:()=>({cart,files,copies,edit,service,cfg,expected,active,step,message,draftBroken}),
    set:s=>{if('cart'in s)cart=s.cart;if('files'in s)files=s.files;if('copies'in s)copies=s.copies;if('cfg'in s)cfg=s.cfg;if('service'in s)service=s.service;if('active'in s)active=s.active;if('step'in s)step=s.step;if('edit'in s)edit=s.edit;},
    context:()=>typeof contextId==='undefined'?null:contextId,
    load:id=>loadContext(id),saveContext:()=>saveContext(),
    retain:(id,files)=>contexts.set(id,{rowId:null,snapshot:{files,cfg:{notes:''}}})
  }; void start();`);
  vm.runInContext(ui,context,{filename:old?'4.3/ui.js':'candidate/ui.js'});await flush();
  assert.ok(context.FMProState,'UI did not initialize');
  const emit=async(type,target)=>{for(const fn of events[type]??[])await fn({target,type});await flush()};
  const click=dataset=>{
    const button={dataset,disabled:false};
    return emit('click',{closest:s=>s==='button'?button:null});
  };
  const change=async(key,value,type)=>{
    const el=new Element();el.dataset.config=key;el.type=type||(typeof value==='number'?'number':'text');
    el.value=String(value);el.valueAsNumber=Number(value);el.min=key==='lam'?'0':'1';el.max='999';el.checked=value===true;
    await emit('change',el);return el;
  };
  return {context,M:context.FMPro,api:context.__test,nodes,store,click,change,analyzedCount:()=>analyzedCount};
}
function row(M,service,cfg={},n=1,id=1){return {id,service,cfg:{...M.def(),...cfg},fileCount:n,fileCopies:[],files:[],hadNotes:false}}
function privateFree(store) {
  const text=JSON.stringify([...store.map]);
  assert.ok(!text.includes(PRIVATE)&&!text.includes(FILE_NAME),'Names/free-form notes leaked into draft storage');
}
const passed=[];
async function test(name,fn){await fn();passed.push(name);console.log('PASS '+name)}

(async()=>{
  await test('FM-A01 real 4.3 reader: full cart old → new → old → new, unchanged goods and quantities',async()=>{
    const old=await fixture({old:true});
    const photos=row(old.M,'photos',{copies:2,individual:true,notes:PRIVATE},2);
    photos.fileCopies=[1,3];photos.files=[analyzed(neutral()),analyzed(neutral('second.jpg'))];
    const rows=[photos,row(old.M,'mugs',{sku:'classic',copies:2},0,2),row(old.M,'id',{idFormat:'4x6',copies:2},1,3),row(old.M,'documents',{docFormat:'A3',lam:2,pages:'1,3-5'},1,4)];
    old.api.set({cart:rows});old.api.remember();privateFree(old.store);
    const new1=await fixture({store:old.store});assert.equal(new1.api.state().draftBroken,false);
    const extra=row(new1.M,'scan',{},0,5);assert.equal(extra.cfg.sku,'');
    new1.api.set({cart:[...new1.api.state().cart,extra]});new1.api.remember();
    assert.equal(extra.cfg.sku,'','Serialization changed the live empty SKU');
    const expected=plain(JSON.parse(new1.store.getItem(KEY)).rows);
    assert.equal(expected.at(-1).cfg.sku,'10335');
    const oldAgain=await fixture({old:true,store:new1.store});
    assert.equal(oldAgain.api.state().draftBroken,false);assert.equal(oldAgain.api.state().cart.length,5);
    assert.deepEqual(plain(JSON.parse(oldAgain.store.getItem(KEY)).rows),expected);
    const newAgain=await fixture({store:oldAgain.store});
    assert.equal(newAgain.api.state().draftBroken,false);
    assert.deepEqual(plain(JSON.parse(newAgain.store.getItem(KEY)).rows),expected);
    assert.deepEqual(plain(newAgain.api.state().cart[0].fileCopies),[1,3]);
    assert.equal(newAgain.api.state().cart[1].cfg.sku,'classic');
    assert.equal(newAgain.api.state().cart[2].cfg.idFormat,'4x6');
    assert.equal(newAgain.api.state().cart[3].cfg.docFormat,'A3');
    assert.equal(newAgain.api.state().cart[0].hadNotes,true);privateFree(newAgain.store);
  });

  await test('FM-A01 active non-mug and deliberately selected mug survive old/new roundtrip',async()=>{
    for(const [service,cfg] of [['photos',{copies:7}],['documents',{pages:'2-5',copies:3}],['mugs',{sku:'21371',copies:2}]]){
      const current=await fixture();
      await current.click({service});
      for(const [key,value] of Object.entries(cfg))await current.change(key,value);
      const before=JSON.parse(current.store.getItem(KEY));
      assert.equal(before.active.service,service);
      const old=await fixture({old:true,store:current.store});
      assert.equal(old.api.state().draftBroken,false);assert.equal(old.api.state().service,service);
      const next=await fixture({store:old.store});assert.equal(next.api.state().draftBroken,false);
      assert.equal(next.api.state().service,service);assert.equal(next.api.state().active,true);
      for(const [key,value] of Object.entries(cfg))assert.equal(next.api.state().cfg[key],value);
    }
  });

  await test('FM-A01 unselected mug reload: empty SKU, no implicit product, no private sidecar content',async()=>{
    const current=await fixture();await current.click({service:'mugs'});
    await current.change('copies',3);await current.change('notes',PRIVATE);
    await current.api.addFiles([neutral()]);
    const raw=current.store.getItem(KEY),saved=JSON.parse(raw),pending=JSON.parse(current.store.getItem(PENDING));
    assert.equal(saved.mugPending,true);assert.ok(!saved.active);assert.deepEqual(saved.rows,[]);
    assert.equal(pending.base,raw);assert.equal(pending.active.cfg.sku,'');assert.equal(pending.active.fileCount,1);
    privateFree(current.store);
    const next=await fixture({store:current.store}),state=next.api.state();
    assert.equal(state.draftBroken,false);assert.equal(state.service,'mugs');assert.equal(state.active,true);
    assert.equal(state.cfg.sku,'');assert.equal(state.cfg.copies,3);assert.equal(state.expected,1);
    assert.throws(()=>next.M.quote(row(next.M,'mugs')),/выберите/i);
    assert.equal(state.cfg.notes,'');assert.equal(state.files.length,0);privateFree(next.store);
  });

  await test('FM-A01 old UI render/save/clear invalidate pending mug without resurrection, with visible notice',async()=>{
    for(const operation of ['render','save','clear']){
      const current=await fixture();
      const saved=row(current.M,'id',{copies:2},1);current.api.set({cart:operation==='clear'?[]:[saved]});
      await current.click({service:'mugs'});await current.change('copies',3);
      const old=await fixture({old:true,store:current.store});
      assert.equal(old.api.state().draftBroken,false);
      assert.equal(old.api.state().active,false,'Old UI invented a selected mug');
      assert.equal(JSON.parse(old.store.getItem(KEY)).mugPending,undefined,'Actual old render did not rewrite the marker');
      if(operation==='save'){
        await old.click({service:'id'});await old.change('copies',4);
      }
      if(operation==='clear')await old.click({action:'clearBroken'});
      assert.notEqual(old.store.getItem(KEY),JSON.parse(old.store.getItem(PENDING)).base);
      const next=await fixture({store:old.store});
      assert.equal(next.api.state().draftBroken,false);assert.notEqual(next.api.state().service,'mugs');
      assert.match(next.nodes.get('pro-main').innerHTML,/Незавершённый выбор кружки задайте заново/);
      assert.equal(next.store.getItem(PENDING),null);
      assert.equal(next.api.state().cart.length,operation==='clear'?0:1);
      if(operation==='save')assert.equal(next.api.state().cfg.copies,4);
    }
  });

  await test('FM-A01 changed or missing legacy record never revives a stale sidecar',async()=>{
    for(const missing of [false,true]){
      const current=await fixture();await current.click({service:'mugs'});await current.change('copies',8);
      if(missing)current.store.removeItem(KEY);
      else current.store.setItem(KEY,JSON.stringify({version:2,rows:[current.M.draft([row(current.M,'mugs',{sku:'classic'},0)]).rows[0]],mugPending:true}));
      const next=await fixture({store:current.store});assert.equal(next.api.state().active,false);
      assert.match(next.nodes.get('pro-main').innerHTML,/Незавершённый выбор кружки задайте заново/);
      assert.equal(next.store.getItem(PENDING),null);
    }
  });

  await test('F5 individual copies: reversed file reselection requires confirmation, then saves exactly one count per file',async()=>{
    for(const chunkSize of [4,2]){
      const current=await fixture(),counts=[1,3,5,7];
      const names=['restore-a.jpg','restore-b.jpg','restore-c.jpg','restore-d.jpg'];
      const photos=row(current.M,'photos',{copies:5,individual:true},4);
      photos.files=names.map(name=>analyzed(neutral(name)));photos.fileCopies=[...counts];
      current.api.set({cart:[photos,row(current.M,'mugs',{sku:'classic'},0,2),row(current.M,'id',{},1,3)]});
      current.api.remember();
      const reloaded=await fixture({store:current.store});
      assert.equal(reloaded.api.state().cart[0].files.length,0);
      assert.deepEqual(plain(reloaded.api.state().cart[0].fileCopies),counts);
      await reloaded.click({action:'edit',id:'1'});
      const reversed=[...names].reverse();
      for(let i=0;i<reversed.length;i+=chunkSize)
        await reloaded.api.addFiles(reversed.slice(i,i+chunkSize).map(name=>neutral(name)));
      await reloaded.click({action:'params'});
      assert.equal(reloaded.api.saveRow(),false,'Restored counts were accepted without confirming the new file mapping');
      assert.equal(reloaded.api.state().cart[0].files.length,0,'Unconfirmed files overwrote the saved cart');
      await reloaded.click({action:'confirmCopies'});
      assert.equal(reloaded.api.saveRow(),true,'Confirmed mapping did not save: '+JSON.stringify({copies:reloaded.api.state().copies,message:reloaded.api.state().message}));
      const restored=reloaded.api.state().cart[0];
      assert.equal(restored.files.length,4);assert.deepEqual(plain(restored.fileCopies),counts);
      assert.deepEqual(plain(restored.files.map(f=>f.file.name)),reversed);
      assert.equal(reloaded.M.totals(reloaded.api.state().cart).known,1660);
      const text=reloaded.M.orderText(reloaded.api.state().cart);
      reversed.forEach((name,i)=>assert.ok(text.includes(name+' — '+counts[i]+' экз.')));
      assert.deepEqual(JSON.parse(reloaded.store.getItem(KEY)).rows[0].fileCopies,counts);
    }
  });

  await test('FM-A03 replace a file at 100 MiB without counting the old editable row or history memory',async()=>{
    const f=await fixture(),originals=Array.from({length:4},(_,i)=>analyzed(neutral('original-'+i+'.jpg',25*MiB)));
    const saved=row(f.M,'photos',{individual:true},4);saved.files=originals;saved.fileCopies=[1,3,5,7];
    f.api.set({cart:[saved]});await f.click({action:'edit',id:'1'});
    await f.click({action:'removeFile',index:'3'});
    f.api.retain(900,[analyzed(neutral('history-only.jpg',25*MiB))]);
    assert.equal(f.api.totalBytes(),75*MiB);
    await f.api.addFiles([neutral('replacement.jpg',25*MiB)]);
    assert.equal(f.api.state().files.length,4);assert.equal(f.analyzedCount(),1);
    assert.equal(f.api.totalBytes(),100*MiB);assert.equal(saved.files[3],originals[3],'Unsaved edit mutated saved order');
    assert.equal(f.api.saveRow(),true);
    assert.equal(f.api.state().cart[0].files[3].file.name,'replacement.jpg');
    assert.deepEqual(plain(f.api.state().cart[0].fileCopies),[1,3,5,1]);
  });

  await test('FM-A03 remaining cart rows still consume quota, save rechecks dormant drafts',async()=>{
    const f=await fixture(),a=row(f.M,'photos',{},3,1),b=row(f.M,'photos',{},1,2);
    a.files=Array.from({length:3},(_,i)=>analyzed(neutral('a-'+i+'.jpg',25*MiB)));b.files=[analyzed(neutral('b.jpg',25*MiB))];
    f.api.set({cart:[a,b]});f.api.editRow(1);await f.click({action:'removeFile',index:'2'});
    assert.equal(f.api.totalBytes(),75*MiB);await f.api.addFiles([neutral('new.jpg',25*MiB)]);
    assert.equal(f.api.totalBytes(),100*MiB);await f.api.addFiles([neutral('excess.jpg',1)]);
    assert.equal(f.api.state().files.length,3);assert.match(f.api.state().message,/превышен лимит/);
    // A draft created earlier can become too large after a different row is saved.
    f.api.set({files:[...a.files,analyzed(neutral('dormant.jpg',1))],copies:[1,1,1,1]});
    assert.equal(f.api.saveRow(),false);assert.equal(f.api.state().cart[0],a);
    assert.match(f.api.state().message,/100 МиБ/);
  });

  await test('FM-A03 async quota remains attached to its editing row after history switches context',async()=>{
    let release,hold=true;
    const latch=new Promise(resolve=>release=resolve);
    const f=await fixture({analyze:async file=>{if(hold){hold=false;await latch}return analyzed(file)}});
    const a=row(f.M,'photos',{},3,1),b=row(f.M,'photos',{},1,2);
    a.files=Array.from({length:3},(_,i)=>analyzed(neutral('a-'+i+'.jpg',20*MiB)));b.files=[analyzed(neutral('b.jpg',20*MiB))];
    f.api.set({cart:[a,b]});f.api.editRow(2);const bContext=f.api.context();
    f.api.editRow(1);await f.click({action:'removeFile',index:'2'});const aContext=f.api.context();
    const adding=f.api.addFiles([neutral('a-new-1.jpg',20*MiB),neutral('a-new-2.jpg',20*MiB)]);
    await flush();assert.equal(f.api.load(bContext),true);release();await adding;
    assert.equal(f.api.state().edit,2);assert.equal(f.api.state().files.length,1);
    assert.equal(f.api.load(aContext),true);assert.equal(f.api.state().files.length,4);
    assert.equal(f.api.totalBytes(),100*MiB);assert.equal(f.api.state().cart[0].files.length,3);
  });

  await test('FM-A04 lamination uses selected paper format, A4=150/sheet, A3 explicit unknown',async()=>{
    const f=await fixture();
    for(const format of ['A4','A3'])for(const count of [0,1,2]){
      const r=row(f.M,'documents',{docFormat:format,lam:count});
      f.api.set({service:'documents',cfg:r.cfg});
      assert.ok(f.api.params().includes('Ламинация '+format+' (листов)'));
      const q=f.M.quote(r);assert.equal(q.known,format==='A4'?150*count:0);assert.equal(q.unknown,true);
      if(count){assert.ok(f.M.orderText([r]).includes('Ламинация '+count+' лист. '+format));if(format==='A3')assert.match(q.detail,/цену уточним/)}
    }
    await f.change('lam',2);await f.change('docFormat','A4');assert.equal(f.api.state().cfg.lam,2);
    assert.equal(f.M.quote(row(f.M,'documents',f.api.state().cfg)).known,300);
    await f.change('docFormat','A3');assert.equal(f.api.state().cfg.lam,2);
    assert.equal(f.M.quote(row(f.M,'documents',f.api.state().cfg)).known,0);
  });

  await test('FM-A05 empty/Все pages normalize to all; ranges remain strict and help is visible/linked',async()=>{
    const f=await fixture();await f.click({service:'documents'});
    for(const pages of ['', ' ', 'Все', ' все ', 'ВСЕ']){
      const field=await f.change('pages',pages);assert.equal(f.api.state().cfg.pages,'');
      assert.equal(field.attributes['aria-invalid'],'false');
      assert.equal(f.M.config({...f.M.def(),pages}).pages,'');
    }
    await f.change('pages','1, 3 – 5');assert.equal(f.api.state().cfg.pages,'1,3-5');
    for(const pages of ['0','6-2','1,,3','1-2-5','10000','Все,2']){
      const field=await f.change('pages',pages);assert.equal(field.attributes['aria-invalid'],'true');
      assert.equal(f.api.state().cfg.pages,'1,3-5');assert.equal(f.api.saveRow(),false);
    }
    const html=f.api.params();assert.match(html,/id="pro-pages-help">Пусто — все страницы/);
    assert.match(html,/aria-describedby="pro-error-pages pro-pages-help"/);
    assert.match(html,/placeholder="Например, 1,3–5"/);
    await f.change('pages','Все');assert.equal(f.api.state().cfg.pages,'');
    const r=row(f.M,'documents',f.api.state().cfg);assert.match(f.M.orderText([r]),/Все страницы/);
    assert.ok(!('pages' in f.context.FotoMagSmartBridge.plan([r]).fields.printOptions));
  });

  await test('Control: approved mixed total remains 1800 and invalid SKU never becomes a chosen product',async()=>{
    const f=await fixture(),cart=[row(f.M,'photos',{copies:5},4),row(f.M,'mugs',{sku:'classic'},0,2),row(f.M,'id',{},1,3)];
    assert.equal(f.M.totals(cart).known,1800);assert.equal(f.M.totals(cart).unknown,false);
    assert.equal(f.M.def().sku,'');assert.equal(f.M.draft([row(f.M,'mugs',{},0)],true).rows[0].cfg.sku,'');
    assert.throws(()=>f.M.draft([row(f.M,'mugs',{},0)]));
    assert.throws(()=>f.M.draft([row(f.M,'photos',{sku:'missing'},1)]));
  });
  console.log('PASS Smart Order 4.3.3: '+passed.length+' targeted groups; no network or orders');
})().catch(error=>{console.error(error.stack);process.exitCode=1});
