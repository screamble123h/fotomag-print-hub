/* Smart Order PRO 4.2 — isolated working client preview. */
(() => {
'use strict';
const M=window.FMPro,main=document.querySelector('#pro-main'),foot=document.querySelector('#pro-footer');
if(!FMTransfer.sourceAllowed()){main.textContent='Откройте Smart Order по официальному адресу FotoMag.';return;}
const esc=x=>String(x??'').replace(/[&<>"']/g,v=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[v]));
const money=n=>n.toLocaleString('ru-RU')+' ₽';
const price=q=>q.unknown?(q.known?money(q.known)+' + уточнение':'Цену уточним'):money(q.known);
const services={photos:['Фотопечать','от 35 ₽ · 10×15','photo'],id:['Фото на документы','450 ₽ за комплект','id'],documents:['Печать документов','Стоимость по заданию','doc'],mugs:['Кружки с фото','139 моделей','gift'],gifts:['Фотосувениры','28 направлений','gift'],restore:['Реставрация','По согласованию','restore'],scan:['Оцифровка','По согласованию','scan'],other:['Индивидуальный заказ','По согласованию','other']};
let cart=[],service='photos',cfg=M.def(),files=[],copies=[],edit=null,expected=0,hadNotes=false,step=0,seq=0,busy=false,message='',draftBroken=false,channel='direct',query='',series='',active=false,restoredCopies=[],copiesNeedReview=false;
const b=(action,text,classes='',attrs='')=>'<button type="button" class="'+classes+'" data-action="'+action+'" '+attrs+'>'+text+'</button>';
const heading=(title,desc='')=>'<div class="topline">'+b('back','‹ Назад','back',step===0?'disabled':'')+'<span>Шаг '+Math.min(step+1,6)+' из 6</span></div><div class="progressbar">'+Array.from({length:6},(_,i)=>'<i class="'+(i<=step?'on':'')+'"></i>').join('')+'</div><h1>'+esc(title)+'</h1><p class="lead">'+esc(desc)+'</p>';
const opt=(v,l,current)=>'<option value="'+esc(v)+'" '+(current===v?'selected':'')+'>'+esc(l)+'</option>';
const select=(key,label,options)=>'<label>'+esc(label)+'<select data-config="'+key+'">'+options.map(v=>Array.isArray(v)?opt(v[0],v[1],cfg[key]):opt(v,v,cfg[key])).join('')+'</select></label>';
const num=(key,label,min=1,max=999)=>'<label>'+esc(label)+'<input type="number" min="'+min+'" max="'+max+'" step="1" data-config="'+key+'" value="'+esc(cfg[key])+'"></label>';
const choice=(key,values)=>'<div class="choicegrid">'+values.map(v=>{let [k,t,s]=Array.isArray(v)?v:[v,v,''];return '<button type="button" class="chip '+(cfg[key]===k?'selected':'')+'" data-set="'+key+'" data-value="'+esc(k)+'" aria-pressed="'+(cfg[key]===k)+'">'+esc(t)+(s?'<small>'+esc(s)+'</small>':'')+'</button>'}).join('')+'</div>';
function go(n){step=n;message='';render();window.scrollTo(0,0)}
function warn(t){message=t;render()}
function row(){return {id:edit??seq+1,service,cfg:{...cfg},files:[...files],fileCount:files.length||expected,fileCopies:cfg.individual?[...copies]:[],hadNotes:hadNotes&&!cfg.notes}}
function remember(){
 if(draftBroken)return;
 try{const saved=M.draft(cart);if(active){const r=row();r.fileCount=expected||files.length;if(r.cfg.individual)r.fileCopies=Array.from({length:r.fileCount},(_,i)=>copies[i]??restoredCopies[i]??r.cfg.copies);saved.active=M.draft([r]).rows[0];saved.edit=edit;}sessionStorage.setItem(M.key,JSON.stringify(saved))}catch(_){message='Черновик не сохранился. Не закрывайте страницу.'}
}
function clearCurrent(){
 for(const f of files)if(!cart.some(r=>r.files.includes(f)))M.release(f);
 files=[];copies=[];expected=0;edit=null;hadNotes=false;cfg=M.def();query='';series='';active=false;restoredCopies=[];copiesNeedReview=false;
}
function totalBytes(){return [...new Set([...files,...cart.flatMap(r=>r.files)])].reduce((n,f)=>n+f.size,0)}
function hero(key,title,amount,sub){
 return '<div class="hero"><div><small>'+esc(title)+'</small><strong>'+esc(amount)+'</strong><span>'+esc(sub)+'</span></div><div class="art '+key+'" aria-hidden="true"></div></div>';
}
function chooseScreen(){
 return heading('Что изготовим?','Выберите услугу, добавьте файлы и получите предварительный расчёт.')+
 '<div class="servicegrid">'+Object.entries(services).map(([k,a])=>'<button class="servicecard" type="button" data-service="'+k+'"><span class="serviceart '+a[2]+'">'+(a[2]==='doc'?'PDF':a[2]==='restore'?'✦':a[2]==='scan'?'▤':a[2]==='other'?'＋':'')+'</span><b>'+esc(a[0])+'</b><small>'+esc(a[1])+'</small></button>').join('')+'</div>'+
 '<div class="panel"><b>Ваш заказ</b><p>Позиций в корзине: '+cart.length+'</p>'+b('cart','Открыть корзину','primary')+'</div>';
}
function duplicate(f){return !!f.hash&&files.filter(x=>x.hash===f.hash).length>1}
function fileList(){
 return files.map((f,i)=>{
  const q=M.quality(f,service,cfg);
  return '<div class="filecard"><div class="thumb">'+(f.url?'<img src="'+esc(f.url)+'" alt="Предпросмотр файла">':'<b>'+esc(f.ext.toUpperCase())+'</b>')+'</div><div class="fileinfo"><b>'+esc(f.file.name)+'</b><small>'+Math.ceil(f.size/1024)+' КиБ</small><span class="'+q.severity+'">'+esc(q.text)+'</span>'+(duplicate(f)?'<span class="warn">Совпадают байты; обе копии сохранены</span>':'')+(service==='photos'&&cfg.individual?'<label>Экземпляров<input type="number" min="1" max="999" data-file-copies="'+i+'" value="'+copies[i]+'"></label>':'')+'</div>'+b('removeFile','×','remove','data-index="'+i+'" aria-label="Убрать файл"')+'</div>';
 }).join('');
}
function fileScreen(){
 return heading('Добавьте файлы',M.labels[service])+
 (expected&&files.length!==expected?'<p class="notice">В черновике было '+expected+' файл(ов). Выберите их заново: содержимое не сохранялось.</p>'+b('acceptCount','Подтвердить новое число файлов','secondary'):'')+
 '<label class="picker">↑<b>Выбрать файлы</b><small>До 10 · 25 МиБ каждый · 100 МиБ всего</small><input type="file" id="pro-files" multiple accept=".jpg,.jpeg,.png,.webp,.heic,.heif,.pdf,.docx,.xlsx"></label>'+
 '<div class="filelist">'+fileList()+'</div><p class="fine">Файлы анализируются на вашем устройстве. Совпадающие снимки не удаляются автоматически.</p>';
}
function catalogScreen(){
 let rows=M.catalog().filter(x=>(!series||x.series===series)&&(!query||[M.skuKey(x),x.name,x.series,x.color].join(' ').toLowerCase().includes(query.toLowerCase())));
 const picked=M.item(cfg.sku),img=x=>x.image?'<img loading="lazy" src="../../'+esc(x.image)+'" alt="'+esc(x.name)+'">':'<div class="noimage">Фото модели не подтверждено</div>';
 return '<div class="panel mugchosen">'+img(picked)+'<div><b>'+esc(picked.name)+'</b><small>'+esc(picked.color)+' · '+esc(picked.sku??'Без артикула')+'</small><strong>'+esc(picked.price===null?'Цену уточним':money(picked.price))+'</strong></div></div>'+
 '<label>Поиск модели<input id="mug-search" type="search" value="'+esc(query)+'" maxlength="80" placeholder="Название, цвет, артикул"></label>'+
 '<label>Серия<select id="mug-series">'+opt('','Все 31 серия',series)+[...new Set(M.catalog().map(x=>x.series))].map(x=>opt(x,x,series)).join('')+'</select></label><p class="fine">Найдено: '+rows.length+'. Показаны первые 12; уточните поиск.</p><div class="servicegrid">'+rows.slice(0,12).map(x=>'<button type="button" class="servicecard product '+(cfg.sku===M.skuKey(x)?'selected':'')+'" data-set="sku" data-value="'+esc(M.skuKey(x))+'">'+img(x)+'<b>'+esc(x.series)+'</b><small>'+esc(x.color)+' · '+esc(x.sku??'Без артикула')+'</small><strong>'+esc(x.price===null?'Цену уточним':money(x.price))+'</strong></button>').join('')+'</div>';
}
function params(){
 let h=heading('Настройте заказ',M.labels[service]);
 if(service==='photos'){
  h+=hero('photo','10×15 см','от 35 ₽','Струйная · 55 ₽ сублимация')+'<h2>Размер фото</h2>'+choice('format',[['10x15','10×15','см'],['15x21','15×21','см'],['21x30','21×30','см']])+'<h2>Бумага</h2>'+choice('paper',M.enums.paper)+'<h2>Способ печати</h2>'+choice('method',M.enums.method)+'<h2>Размещение</h2>'+choice('framing',[['Целиком с полями','Целиком','с полями'],['По формату с обрезкой','По формату','с обрезкой']])+'<label class="check"><input type="checkbox" data-config="individual" '+(cfg.individual?'checked':'')+'>Индивидуальное количество каждого фото</label>'+(cfg.individual?'':num('copies','Экземпляров каждого фото'));
 }else if(service==='id'){
  h+=hero('id','Стоимость комплекта','450 ₽','Из вашего снимка, без новой съёмки')+'<h2>Комплект</h2>'+choice('idFormat',Object.entries(M.idFormats).map(([k,v])=>[k,v[0],v[1]+' шт.']))+num('copies','Комплектов')+'<p class="notice">Прямой взгляд, ровные плечи, мягкий свет, без фильтров. Для паспорта РФ — без изменения внешности. Новая съёмка в FotoMag отдельно: 750 / 850 ₽.</p>';
 }else if(service==='documents'){
  h+=select('docFormat','Бумага',M.enums.docFormat)+select('color','Цветность',M.enums.color)+select('sides','Стороны',M.enums.sides)+select('scale','Масштаб',M.enums.scale)+'<label>Страницы<input data-config="pages" value="'+esc(cfg.pages)+'" maxlength="80" placeholder="Все или 1,3–5"></label>'+num('copies','Экземпляров каждого документа')+num('lam','Ламинация (листов A4)',0);
 }else if(service==='mugs'){h+=catalogScreen()+num('copies','Количество кружек')+(files.some(f=>f.url)?'<div class="panel"><b>Фото для нанесения</b><div class="mugmock"><img src="'+esc(files.find(f=>f.url).url)+'" alt="Демонстрация фотографии"></div><small>Схема области нанесения, не производственный макет.</small></div>':'')}
 else if(service==='gifts'){h+=select('gift','Изделие',[['','Выберите изделие'],...M.gifts()])+num('copies','Количество')}
 else h+=num('copies','Количество');
 if((service==='photos'||service==='id')&&files.some(f=>f.url)){h+='<div class="panel"><h2>Предпросмотр печати</h2><canvas id="crop-preview" width="300" height="300" aria-label="Предварительный вид отпечатка"></canvas><p class="fine">Белые поля или центральная обрезка. Изображение не меняется.</p></div>'}
 if(service==='photos'&&cfg.individual&&copiesNeedReview){h+='<p class="notice">Количество восстановлено по прежнему порядку. Сверьте его с заново выбранными фотографиями.</p>'+b('confirmCopies','Подтверждаю соответствие количества снимкам','secondary')}
 h+='<div class="filelist">'+fileList()+'</div><label>Пожелания (по желанию)<textarea data-config="notes" maxlength="500" rows="3" placeholder="Комментарий сотруднику">'+esc(cfg.notes)+'</textarea></label>';
 try{let q=M.quote(row());h+='<div class="quote">Предварительная стоимость<strong>'+esc(price(q))+'</strong><small>'+esc(q.detail)+'</small></div>'}catch(_){h+='<p class="warn">Проверьте параметры</p>'}
 return h;
}
function cardLine(r,i,editable){
 const q=M.quote(r),m=r.service==='mugs'?M.item(r.cfg.sku):null;
 return '<article class="cartline">'+(m?(m.image?'<img src="../../'+esc(m.image)+'" alt="">':'<div class="noimage mini">Нет фото</div>'):'<span class="cartmark">'+(i+1)+'</span>')+'<div><h3>'+esc(M.labels[r.service])+'</h3><p>'+esc(q.detail)+'</p><small>Файлов: '+r.fileCount+(r.files.length!==r.fileCount?' · выбрать заново':'')+(r.hadNotes&&!r.cfg.notes?' · восстановить пожелания':'')+'</small><strong>'+esc(price(q))+'</strong>'+(editable?'<div class="actions">'+b('edit','Изменить','secondary','data-id="'+r.id+'"')+b('delete','Удалить','secondary','data-id="'+r.id+'"')+'</div>':'')+'</div></article>';
}
function cartScreen(){
 const t=M.totals(cart);
 return heading('Ваша корзина','Все услуги в одном предварительном заказе.')+'<div class="quote">Предварительная сумма<strong>'+esc(price(t))+'</strong><small>'+cart.length+' позиций · итог подтвердит сотрудник</small></div>'+
 cart.map((r,i)=>cardLine(r,i,true)).join('')+(!cart.length?'<p>Пока нет позиций.</p>':'')+b('new','＋ Добавить услугу','secondary')+'<p class="fine">Смешанный заказ передаётся сотруднику как единое техническое задание, без автоматического создания нескольких заявок.</p>';
}
function review(){
 const t=M.totals(cart),p=M.transferable(cart);
 return heading('Проверьте заказ','Услуги, параметры, файлы и стоимость перед передачей.')+cart.map((r,i)=>cardLine(r,i,false)).join('')+'<div class="quote">Предварительная стоимость<strong>'+esc(price(t))+'</strong></div><div class="panel"><h2>Как передать заказ</h2><p>'+esc(p.mode==='direct'?'Параметры совместимы со штатной формой. После перехода выберите файлы заново.':p.reason)+'</p><p class="fine">Ничего не отправлено. Заказ принимается только после подтверждения сотрудником или сервером.</p></div><label>Техническое задание для сотрудника<textarea id="pro-order-text" readonly rows="8">'+esc(M.orderText(cart))+'</textarea></label>'+b('copy','Скопировать задание','secondary');
}
function channelLinks(channel){
 const links=channel==='human'?[["MAX", "https://max.ru/u/f9LHodD0cOJ4xQH5eXwmG7FE-sm42CyZd4DzqF_2BbIDG9GFNtKI4fbc5LU"], ["Telegram", "https://t.me/Gug18aa"], ["ВКонтакте", "https://vk.com/write103477713"], ["E-mail", "mailto:kodakprint@yandex.ru"], ["SMS", "sms:+79124665090"]]:[["MAX", "https://max.ru/id180904019369_bot"], ["Telegram", "https://t.me/fotomag_orders_bot"], ["ВКонтакте", "https://vk.com/write-20848548"]];
 return '<div class="channel-links">'+links.map(([label,href])=>'<a class="channel-link" href="'+esc(href)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>').join('')+'</div>';
}
function handoffOpened(){try{return sessionStorage.getItem('fotomag.smart.opened.43')!==null}catch(_){return true}}
function send(){
 const p=M.transferable(cart),opened=handoffOpened();
 return heading('Выберите способ','Выберите способ передачи. Оплата после согласования стоимости.')+
 '<div class="routegrid">'+['direct','human','bot'].map(k=>'<button type="button" class="chip '+(channel===k?'selected':'')+'" data-route="'+k+'">'+({direct:'Файлы',human:'Сотрудник',bot:'Бот'}[k])+'</button>').join('')+'</div>'+
 (channel==='direct'?'<div class="panel"><h2>Через форму FotoMag</h2><p>'+esc(p.mode==='direct'?'Прямая загрузка работает в сети AGFA. Передаются только параметры. Вложения выберите заново и проверьте итоговое количество.':p.reason)+'</p>'+b('transfer','Открыть форму в AGFA','primary',p.mode==='direct'&&!opened?'':'disabled')+(opened?'<p class="notice">Форма уже открывалась. Проверьте предыдущую вкладку и квитанцию.</p>'+b('reopen','Предыдущая заявка проверена — разрешить переход','secondary'):'')+'</div>':'<div class="panel"><h2>'+ (channel==='human'?'Личное обращение':'Бот FotoMag')+'</h2><p>'+ (channel==='human'?'MAX · Telegram · VK · E-mail · SMS':'MAX · Telegram · VK')+'</p><p>Скопируйте задание, откройте нужный канал и прикрепите файлы вручную.</p>'+channelLinks(channel)+'</div>')+
 '<label>Готовое описание<textarea id="pro-order-text" readonly rows="9">'+esc(M.orderText(cart))+'</textarea></label>'+b('copy','Скопировать описание','secondary');
}
function drawPreview(){
 const c=document.querySelector('#crop-preview'),f=files.find(x=>x.url);
 if(!c||!f)return;const q=M.quality(f,service,cfg),mm=q.mm;if(!mm)return;
 const scale=Math.min(300/mm[0],300/mm[1]);c.width=Math.round(mm[0]*scale);c.height=Math.round(mm[1]*scale);
 const ctx=c.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);
 const im=new Image();im.onload=()=>{if(!c.isConnected)return;const ratio=(q.fit?Math.min:Math.max)(c.width/im.naturalWidth,c.height/im.naturalHeight);ctx.drawImage(im,(c.width-im.naturalWidth*ratio)/2,(c.height-im.naturalHeight*ratio)/2,im.naturalWidth*ratio,im.naturalHeight*ratio)};im.src=f.url;
}
function render(){
 main.innerHTML=[chooseScreen,fileScreen,params,cartScreen,review,send][step]();
 if(message)main.insertAdjacentHTML('afterbegin','<p class="notice" role="status">'+esc(message)+'</p>');
 if(draftBroken)main.insertAdjacentHTML('afterbegin','<p class="notice">Сохранённый черновик не удалось проверить. Он не перезаписан. '+b('clearBroken','Начать новый черновик','secondary')+'</p>');
 foot.hidden=false;foot.innerHTML=step===0?b('cart','Корзина · '+cart.length,'primary'):step===1?b('params','Далее · параметры','primary',busy?'disabled':''):step===2?b('saveRow',edit?'Сохранить изменения':'Добавить в корзину','primary',busy?'disabled':''):step===3?b('review','Проверить заказ','primary',cart.length?'':'disabled'):step===4?b('send','Выбрать способ передачи','primary',cart.length?'':'disabled'):'<p>FotoMag · Ваш лучший кадр</p>';
 if(step===2)drawPreview();
 if(!busy)remember();
 if(busy)main.querySelectorAll('button,input,select,textarea').forEach(x=>x.disabled=true);
}
async function addFiles(list){
 if(busy)return;busy=true;message='Проверяем файлы на устройстве…';render();
 const rejected=[];
 try{
 for(const f of list){
  if(files.length>=10||totalBytes()+f.size>100*1024*1024){rejected.push(f.name+': превышен лимит');continue}
  try{const a=await M.analyze(f);files.push(a);copies.push(restoredCopies[files.length-1]??cfg.copies)}catch(e){rejected.push(f.name+': '+e.message)}
 }
 // Preserve the restored expected count until the user explicitly accepts a change.
 }finally{busy=false;message=rejected.join('; ');render()}
}
function saveRow(){
 try{
  cfg=M.config(cfg);
  if(['photos','id','documents'].includes(service)&&!files.length)throw Error('Сначала добавьте исходные файлы.');
  if(expected&&files.length!==expected)throw Error('Восстановите прежнее число файлов или подтвердите новое число на экране файлов.');
  if(files.some(f=>f.bad))throw Error('Повреждённый файл необходимо заменить.');
  if(service==='photos'&&cfg.individual&&copiesNeedReview)throw Error('Подтвердите соответствие восстановленного количества каждому снимку.');
  if(service==='gifts'&&!cfg.gift)throw Error('Выберите изделие.');
  if(cart.length>=30&&edit===null)throw Error('В корзине максимум 30 позиций.');
  const r=row();M.quote(r);
  if(edit!==null){const i=cart.findIndex(x=>x.id===edit);const old=cart[i];cart[i]=r;for(const f of old.files)if(!r.files.includes(f))M.release(f)}
  else{r.id=++seq;cart.push(r)}
  files=[];clearCurrent();remember();go(3);
 }catch(e){warn(e.message)}
}
function editRow(id){
 const r=cart.find(x=>x.id===id);if(!r)return;
 clearCurrent();active=true;edit=r.id;service=r.service;cfg={...r.cfg};files=[...r.files];expected=r.files.length?0:r.fileCount;restoredCopies=r.cfg.individual?[...r.fileCopies]:[];copiesNeedReview=!!expected&&r.cfg.individual;copies=files.length&&r.cfg.individual?[...r.fileCopies]:files.map(()=>cfg.copies);hadNotes=r.hadNotes;go(files.length||!expected?2:1);
}
function removeRow(id){
 const r=cart.find(x=>x.id===id);if(!r)return;
 cart=cart.filter(x=>x.id!==id);for(const f of r.files)if(!files.includes(f)&&!cart.some(x=>x.files.includes(f)))M.release(f);
 remember();render();
}
document.addEventListener('change',ev=>{
 const t=ev.target;
 if(t.id==='pro-files'){void addFiles(Array.from(t.files));return}
 if(t.id==='mug-search'){query=t.value.trim().slice(0,80);render();return}
 if(t.id==='mug-series'){series=t.value;render();return}
 if(t.dataset.fileCopies!==undefined){const i=Number(t.dataset.fileCopies),n=t.valueAsNumber;if(Number.isInteger(n)&&n>=1&&n<=999)copies[i]=n;else{warn('Количество от 1 до 999.');return}render();return}
 if(t.dataset.config){
  const k=t.dataset.config;if(k==='notes'){cfg.notes=t.value.slice(0,500);remember();return}
  if(t.type==='number'&&!Number.isInteger(t.valueAsNumber)){warn('Введите целое число.');return}
  const value=t.type==='checkbox'?t.checked:t.type==='number'?t.valueAsNumber:t.value;
  if(t.type==='number'&&(value<Number(t.min)||value>Number(t.max))){warn('Проверьте количество.');return}
  cfg[k]=value;if(k==='individual'&&cfg.individual)copies=files.map((_,i)=>copies[i]||cfg.copies);render();
 }
});
document.addEventListener('input',ev=>{if(ev.target.dataset.config==='notes'){cfg.notes=ev.target.value.slice(0,500);remember()}});
document.addEventListener('click',async ev=>{
 const t=ev.target.closest('button');if(!t||t.disabled||busy)return;
 if(t.dataset.service){if(service===t.dataset.service){active=true;go(1);return}if(files.length||expected||cfg.notes||edit!==null){warn('Сначала сохраните текущую позицию или нажмите «Добавить услугу» в корзине для новой позиции.');return}clearCurrent();active=true;service=t.dataset.service;go(1);return}
 if(t.dataset.set){cfg[t.dataset.set]=t.dataset.value;render();return}
 if(t.dataset.route){channel=t.dataset.route;render();return}
 const a=t.dataset.action,id=Number(t.dataset.id);
 switch(a){
 case 'back':if(step===1)go(0);else if(step===2)go(1);else if(step===3)go(0);else if(step===4)go(3);else if(step===5)go(4);else go(3);break;
 case 'new':clearCurrent();go(0);break;
 case 'cart':case 'returnCart':go(3);break;
 case 'params':go(2);break;
 case 'saveRow':saveRow();break;
 case 'edit':editRow(id);break;
 case 'delete':removeRow(id);break;
 case 'removeFile':{const i=Number(t.dataset.index),f=files[i];if(f&&!cart.some(r=>r.files.includes(f)))M.release(f);files.splice(i,1);copies.splice(i,1);render();break}
 case 'acceptCount':expected=0;render();break;
 case 'confirmCopies':if(files.length&&(!expected||files.length===expected)){copiesNeedReview=false;restoredCopies=[...copies];render()}else warn('Сначала восстановите файлы.');break;
 case 'review':go(4);break;
 case 'send':channel='direct';go(5);break;
 case 'copy':{const ta=document.querySelector('#pro-order-text');ta.focus();ta.select();try{await navigator.clipboard.writeText(ta.value);message='Задание скопировано. Оно не отправлено.'}catch(_){message='Текст выделен; скопируйте его вручную.'}render();const area=document.querySelector('#pro-order-text');area?.focus();area?.select();break}
 case 'reopen':{try{sessionStorage.removeItem('fotomag.smart.opened.43');render()}catch(_){warn('Браузер ограничивает доступ к черновику.')}break}
 case 'transfer':{try{const p=M.transferable(cart);if(p.mode!=='direct')throw Error(p.reason);if(handoffOpened())throw Error('Сначала проверьте ранее открытую форму.');const url=FMTransfer.makeURL(cart);sessionStorage.setItem('fotomag.smart.opened.43','1');if(location.origin==='https://fotomag-izhevsk.dynv6.net:8443'){location.assign(url)}else{window.open(url,'_blank','noopener,noreferrer');message='Форма AGFA открывается отдельно. Если недоступна, воспользуйтесь вкладкой «Сотрудник» или «Бот».';render()}}catch(e){warn(e.message)}break}
 case 'clearBroken':{try{sessionStorage.removeItem(M.key);draftBroken=false;remember();render()}catch(_){warn('Хранилище недоступно')}break}
 }
});
async function start(){
 try{
  const [a,b]=await Promise.all([fetch('../../assets/mug-catalog.json',{cache:'no-store'}),fetch('../../souvenirs.html',{cache:'no-store'})]);if(!a.ok||!b.ok)throw Error('Справочники недоступны');
  const j=await a.json(),doc=new DOMParser().parseFromString(await b.text(),'text/html');M.setCatalog(j.items,[...doc.querySelectorAll('input[name=gift]')].map(e=>e.value));
  try{const saved=sessionStorage.getItem(M.key);if(saved){cart=M.restore(saved);seq=Math.max(0,...cart.map(x=>x.id));step=cart.length?3:0;message=cart.length?'Черновик восстановлен. Вложения и свободные пожелания не сохранялись.':'';const raw=JSON.parse(saved);if(raw.active){const a=M.restore(JSON.stringify({version:2,rows:[raw.active]}))[0];if(raw.edit!==null&&!cart.some(r=>r.id===raw.edit))throw Error('Редактируемая позиция не найдена');active=true;service=a.service;cfg=a.cfg;expected=a.fileCount;hadNotes=a.hadNotes;edit=raw.edit;restoredCopies=a.cfg.individual?[...a.fileCopies]:[];copiesNeedReview=a.cfg.individual&&expected>0;step=1;message='Восстановлены настройки. При необходимости повторно выберите файлы и введите пожелания.'}}}catch(_){draftBroken=true}
  window.FMProState=Object.freeze({read:()=>({step,cart:cart.map(r=>({id:r.id,service:r.service,cfg:{...r.cfg},fileCount:r.fileCount,actualFiles:r.files.length,fileCopies:[...r.fileCopies]})),total:M.totals(cart)})});
  render();
 }catch(e){main.textContent='Smart Order остановлен: '+e.message;foot.hidden=true}
}
void start();
})();