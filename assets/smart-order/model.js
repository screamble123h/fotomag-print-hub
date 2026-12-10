/* Client-only Smart Order model. */
(() => {
'use strict';
const kinds=['photos','id','documents','mugs','gifts','restore','scan','other'];
const labels={photos:'Печать фотографий',id:'Фото на документы',documents:'Печать документов',mugs:'Кружки с фотографией',gifts:'Фотосувениры',restore:'Реставрация',scan:'Оцифровка',other:'Индивидуальный заказ'};
const prices=window.FMPrices;
const {matchesProduct,productColor,productURL}=window.FMMugProduct;
const idFormats={'35x45':['35×45 мм',8,[35,45]],'3x4':['30×40 мм',6,[30,40]],'4x6':['40×60 мм',4,[40,60]]};
const dims={'10x15':[100,150],'15x21':[150,210],'21x30':[210,300]};
const enums={format:Object.keys(dims),paper:['Глянцевая','Матовая'],method:['Струйная','Сублимационная'],framing:['Целиком с полями','По формату с обрезкой'],idFormat:Object.keys(idFormats),docFormat:['A4','A3'],color:['Чёрно-белая','Цветная'],sides:['Односторонняя','Двусторонняя'],scale:['Вписать в лист','100%']};
const def=()=>({format:'10x15',paper:'Глянцевая',method:'Струйная',framing:'Целиком с полями',copies:1,individual:false,idFormat:'35x45',docFormat:'A4',color:'Чёрно-белая',sides:'Односторонняя',scale:'Вписать в лист',pages:'',lam:0,sku:'',gift:'',notes:''});
const int=(n,a,b)=>Number.isInteger(n)&&n>=a&&n<=b;
const key='fotomag.smart.pro.42';
let catalog=[],gifts=[];
const skuKey=x=>x.sku===null?'classic':String(x.sku);
function setCatalog(rows,dirs){
if(!Array.isArray(rows)||rows.length!==139||!Array.isArray(dirs)||dirs.length!==28)throw Error('Неполная база каталога');
if(new Set(rows.map(skuKey)).size!==139||new Set(rows.map(x=>x.series)).size!==31||
rows.filter(x=>x.image&&/^assets\/mugs\/\d+\.webp$/.test(x.image)).length!==138||new Set(dirs).size!==28)throw Error('Состав каталога не совпал');
for(const x of rows)if(typeof x.name!=='string'||typeof x.series!=='string'||typeof x.color!=='string'||!(x.price===null||[650,850,1250].includes(x.price))||
(x.sku!==null&&(!/^\d+$/.test(String(x.sku))||x.image!=='assets/mugs/'+x.sku+'.webp'))||x.sku===null&&x.image!==null)throw Error('Некорректная карточка товара');
catalog=rows;gifts=dirs;
}
function item(sku){return catalog.find(x=>skuKey(x)===sku)}
function normalizePages(v){
if(typeof v!=='string'||v.length>80)return null;
const s=v.trim().replace(/\s*([,–-])\s*/g,'$1').replace(/–/g,'-');
if(!s||/^все$/i.test(s))return '';
if(!/^[1-9]\d{0,3}(?:-[1-9]\d{0,3})?(?:,[1-9]\d{0,3}(?:-[1-9]\d{0,3})?)*$/.test(s))return null;
return s.split(',').every(p=>{const [a,b]=p.split('-');return !b||Number(a)<=Number(b)})?s:null;
}
function config(input,store=false){
const x=def();if(!input||typeof input!=='object')throw Error('Некорректные параметры');
for(const [k,allowed] of Object.entries(enums)){
if(!allowed.includes(input[k]))throw Error('Недопустимый параметр '+k);x[k]=input[k];
}
if(!int(input.copies,1,999)||!int(input.lam,0,999)||typeof input.individual!=='boolean')throw Error('Проверьте количество');
x.copies=input.copies;x.lam=input.lam;x.individual=input.individual;
const pages=normalizePages(input.pages);if(pages===null)throw Error('Страницы: например, 1,3–5');x.pages=pages;
if(input.sku!==''&&!item(input.sku))throw Error('Неизвестный артикул');x.sku=input.sku;
if(input.gift!==''&&!gifts.includes(input.gift))throw Error('Неизвестный сувенир');x.gift=input.gift;
if(!store){if(typeof input.notes!=='string'||input.notes.length>500)throw Error('Пожелание до 500 символов');x.notes=input.notes}
return x;
}
function documentCounts({cfg:c,fileCount:n,files}){
if(!n)return null;
const images=files?.length===n&&files.every(f=>imageExt.has(f.ext)&&!f.bad);
const pg=normalizePages(c.pages),chosen=new Set();
if(pg===null||!pg&&!images)return null;
if(pg)for(const part of pg.split(',')){const [a,b=a]=part.split('-').map(Number);for(let i=a;i<=b;i++)chosen.add(i)}
else chosen.add(1);
if(images&&[...chosen].some(i=>i!==1))return null;
const k=chosen.size,t=n*c.copies;
return {sides:k*t,sheets:(c.sides==='Двусторонняя'?Math.ceil(k/2):k)*t,verified:images};
}
function quote(row){
const c=row.cfg,n=row.fileCount;
if(!kinds.includes(row.service)||!int(n,0,10)||!int(c.copies,1,999))throw Error('Некорректная позиция');
let units=c.copies,known=0,unknown=false,detail='';
if(row.service==='photos'){
units=c.individual?(row.fileCopies||[]).reduce((a,v)=>a+v,0):n*c.copies;
if(c.individual&&(!Array.isArray(row.fileCopies)||row.fileCopies.length!==n||!row.fileCopies.every(v=>int(v,1,999))))throw Error('Проверьте количество каждого снимка');
unknown=c.format!=='10x15';known=unknown?0:units*(c.method==='Струйная'?prices.inkjet10x15:prices.dye10x15);
detail=[c.format.replace('x','×')+' см',c.paper,c.method,c.framing,n+' исх.',units+' отп.',c.method==='Сублимационная'&&c.format!=='10x15'?'Возможность печати уточним':''].filter(Boolean).join(' · ');
}else if(row.service==='id'){
known=prices.id450*c.copies;const f=idFormats[c.idFormat];detail=f[0]+' · '+f[1]+' шт. в комплекте · '+c.copies+' компл.';
}else if(row.service==='documents'){
units=c.copies*n;unknown=true;known=c.docFormat==='A4'?prices.lamA4*c.lam:0;
const counts=documentCounts(row);
detail=[c.docFormat,c.color,c.sides,c.scale,c.pages?'Страницы '+c.pages:'Все страницы',c.copies+' экз. каждого файла',counts?(counts.verified?'':'Предварительно по диапазону: ')+counts.sides+' печ. сторон · '+counts.sheets+' лист. '+(counts.verified?'':'(страницы сверим)'):'Число страниц и листов уточним',c.lam?'Ламинация '+c.lam+' лист. '+c.docFormat+(c.docFormat==='A3'?' — цену уточним':''):''].filter(Boolean).join(' · ');
}else if(row.service==='mugs'){
const m=item(c.sku);if(!m)throw Error('Сначала выберите модель кружки.');unknown=m.price===null;known=unknown?0:m.price*c.copies;
detail=[m.name,m.series,productColor(m),m.sku?'Арт. '+m.sku:'Без артикула',c.copies+' шт.'].filter(Boolean).join(' · ');
}else{
unknown=true;detail=[row.service==='gifts'?c.gift:labels[row.service],c.copies+' шт.'].filter(Boolean).join(' · ');
}
return {units,known,unknown,detail};
}
const totals=cart=>cart.reduce((t,row)=>{const q=quote(row);return {known:t.known+q.known,unknown:t.unknown||q.unknown,units:t.units+q.units}}, {known:0,unknown:false,units:0});
function draft(cart,allowIncomplete=false){
return {version:2,rows:cart.map(r=>{
const c=config(r.cfg,true);
if(r.service!=='mugs'&&!c.sku)c.sku='10335';
if(!(allowIncomplete&&r.service==='mugs'&&c.sku===''))quote({...r,cfg:c});
return {id:r.id,service:r.service,cfg:c,fileCount:r.fileCount,fileCopies:c.individual?r.fileCopies:[],hadNotes:!!r.cfg.notes||!!r.hadNotes};
})};
}
function restore(raw,allowIncomplete=false){
const x=JSON.parse(raw);
if(!x||x.version!==2||!Array.isArray(x.rows)||x.rows.length>30)throw Error('Черновик повреждён');
const ids=new Set();
return x.rows.map(r=>{
if(!r||!int(r.id,1,1000000000)||ids.has(r.id)||!kinds.includes(r.service)||!int(r.fileCount,0,10))throw Error('Черновик повреждён');
ids.add(r.id);const c=config(r.cfg,true);
const copies=c.individual?r.fileCopies:[];
if(c.individual&&(!Array.isArray(copies)||copies.length!==r.fileCount||!copies.every(v=>int(v,1,999))))throw Error('Черновик повреждён');
const row={id:r.id,service:r.service,cfg:c,fileCount:r.fileCount,fileCopies:copies,files:[],hadNotes:r.hadNotes===true};
if(!(allowIncomplete&&r.service==='mugs'&&c.sku===''))quote(row);
return row;
});
}
const allowed=new Set(['jpg','jpeg','png','webp','heic','heif','pdf','docx','xlsx']);
const imageExt=new Set(['jpg','jpeg','png','webp','heic','heif']);
const MiB=1024*1024;
async function analyze(file){
const ext=file.name.split('.').pop().toLowerCase();
if(!allowed.has(ext)||!file.size||file.size>25*MiB)throw Error('Файл не поддерживается или превышает 25 МиБ');
const r={file,ext,size:file.size,w:0,h:0,url:'',hash:'',bad:false,manual:false};
if(crypto.subtle){const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer()));r.hash=Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')}
if(imageExt.has(ext)){
const u=URL.createObjectURL(file),im=new Image();im.src=u;
try{await im.decode();r.w=im.naturalWidth;r.h=im.naturalHeight;if(!r.w||!r.h)throw Error('empty');r.url=u}
catch(_){URL.revokeObjectURL(u);if(ext==='heic'||ext==='heif')r.manual=true;else r.bad=true}
}else{
const header=new Uint8Array(await file.slice(0,8).arrayBuffer());
if(ext==='pdf')r.bad=String.fromCharCode(...header.slice(0,5))!=='%PDF-';
else r.bad=header[0]!==80||header[1]!==75;
r.manual=true; // Signature is not content validation.
}
return r;
}
function quality(f,service,c){
if(f.bad)return {text:'Файл не удалось прочитать',severity:'bad'};
if(!f.w||!f.h)return {text:'Требуется проверка содержимого сотрудником',severity:'warn'};
if(!['photos','id'].includes(service))return {text:f.w+' × '+f.h+' px · проверка сотрудником',severity:'ok'};
let mm=(service==='id'?idFormats[c.idFormat][2]:dims[c.format]).slice();
if(service==='photos'&&f.w>f.h)mm.reverse();
const fit=service==='photos'&&c.framing==='Целиком с полями';
const ratios=[f.w/(mm[0]/25.4),f.h/(mm[1]/25.4)],ppi=Math.round((fit?Math.max:Math.min)(...ratios));
const ar=f.w/f.h,target=mm[0]/mm[1],loss=fit?0:Math.round((1-Math.min(ar/target,target/ar))*100);
let text=ppi>=250?'Хорошее разрешение для выбранного размера':ppi>=150?'Возможно снижение качества':'Лучше выбрать меньший формат';
if(loss>=3)text+=' · часть изображения будет обрезана (~'+loss+'% площади)';
if(ppi<150&&service==='photos'&&c.format!=='10x15'){
const smaller=Object.entries(dims).find(([key,d])=>key!==c.format&&d[0]*d[1]<mm[0]*mm[1]&&Math.min(Math.min(f.w,f.h)/(d[0]/25.4),Math.max(f.w,f.h)/(d[1]/25.4))>=150);
if(smaller)text+=' · попробуйте '+smaller[0].replace('x','×')+' см';
}
text+=' · '+f.w+' × '+f.h+' px, ~'+ppi+' ppi';
if(service==='id')text+=' · пригодность для документа проверит специалист';
return {text,severity:ppi>=250&&loss<3?'ok':'warn',ppi,loss,mm,fit};
}
function release(f){if(f?.url)URL.revokeObjectURL(f.url)}
function orderText(cart){
const t=totals(cart);
return ['FotoMag Smart Order — предварительное задание',...cart.map((r,i)=>{
const q=quote(r),m=r.service==='mugs'?item(r.cfg.sku):null;
const details=m?'\n   '+[
'Товар: '+m.name,'Серия: '+m.series,'Цвет / вариант: '+productColor(m),
'Артикул: '+(m.sku||'Без артикула'),
typeof m.price==='number'?'Розничная цена за штуку: '+m.price+' ₽':'Стоимость за штуку: Цену уточним',
'Ссылка на товар: '+productURL(m)
].join('\n   '):'';
return (i+1)+'. '+labels[r.service]+' · '+(m?'Количество: '+r.cfg.copies+' шт.':q.detail)+' · Файлов: '+r.fileCount+' · '+(q.unknown?(q.known?q.known+' ₽ + уточнение':'Цену уточним'):q.known+' ₽')+(r.cfg.notes?' · Пожелания: '+r.cfg.notes:'')+(r.hadNotes&&!r.cfg.notes?' · Пожелания надо восстановить':'')+(r.files.length!==r.fileCount?' · Файлы выбрать заново':'')+details+(r.files.length?'\n   '+r.files.map((f,j)=>(j+1)+') '+f.file.name.replace(/[\r\n]/g,' ') +(r.service==='photos'?' — '+(r.cfg.individual?r.fileCopies[j]:r.cfg.copies)+' экз.':'')).join('\n   '):'')
}), 'Предварительно: '+(t.unknown?(t.known?t.known+' ₽ + позиции к уточнению':'Цену уточним'):t.known+' ₽'),'Не подтверждено сотрудником. Не является принятой заявкой.'].join('\n');
}
function transferable(cart){
if(!Array.isArray(cart)||cart.length!==1)return {mode:'human',reason:'Все позиции смешанного заказа передаются сотруднику одним заданием, не теряются.'};
const r=cart[0];
if(r.hadNotes&&!r.cfg.notes)return {mode:'human',reason:'Восстановите пожелания перед оформлением.'};
if(r.files.length!==r.fileCount||r.files.some(f=>f.bad||(['photos','id'].includes(r.service)&&(!imageExt.has(f.ext)||f.manual))))return {mode:'human',reason:'Выберите файлы заново или согласуйте их со специалистом.'};
return FotoMagSmartBridge.plan(cart);
}
window.FMPro=Object.freeze({kinds,labels,prices,idFormats,dims,enums,def,key,setCatalog,item,skuKey,catalog:()=>catalog,gifts:()=>gifts,matchesProduct,productColor,productURL,config,quote,documentCounts,totals,draft,restore,analyze,quality,release,orderText,transferable});
})();
