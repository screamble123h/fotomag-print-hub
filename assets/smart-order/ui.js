/* Smart Order 4.3.3 — customer interface; no production API calls. */
(() => {
'use strict';
const $=s=>document.querySelector(s);
const M=window.FMPro,main=$('#pro-main'),foot=$('#pro-footer');
if(!FMTransfer.sourceAllowed()){main.textContent='Откройте Smart Order по официальному адресу FotoMag.';return;}
const esc=x=>String(x??'').replace(/[&<>"']/g,v=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[v]));
const money=n=>n.toLocaleString('ru-RU')+' ₽';
const price=q=>q.unknown?(q.known?money(q.known)+' + уточнение':'Цену уточним'):money(q.known);
const services={photos:['Фотопечать','от 35 ₽ · 10×15','photo'],id:['Фото на документы','450 ₽ за комплект','id'],documents:['Печать документов','Стоимость по заданию','doc'],mugs:['Кружки с фото','139 моделей','gift'],gifts:['Фотосувениры','28 направлений','gift'],restore:['Реставрация','По согласованию','restore'],scan:['Оцифровка','По согласованию','scan'],other:['Индивидуальный заказ','По согласованию','other']};
let cart=[],service='photos',cfg=M.def(),files=[],copies=[],edit=null,expected=0,hadNotes=false,step=0,seq=0,busy=false,message='',draftBroken=false,channel='direct',query='',series='',active=false,restoredCopies=[],copiesNeedReview=false;
let catalogShown=12,pendingEntry=null,busyFocus=null;
let previewIndex=0,rawInputs={},inputErrors={},contextId=null,contextSeq=0;
const contexts=new Map(),views=new Map(),pageKey=crypto.randomUUID();
const mugDraftKey=M.key+'.mug';
const recoveryNotice='Настройки восстановлены. Файлы и пожелания укажите заново.';
let historyReady=false,viewIndex=0,viewSeq=0,unloadGuard=false;
const catalogViews=new Map(),live=document.createElement('p');
live.className='sr-only';live.setAttribute('role','status');live.setAttribute('aria-live','polite');main.before(live);
const b=(action,text,classes='',attrs='')=>'<button type="button" class="'+classes+'" data-action="'+action+'" '+attrs+'>'+text+'</button>';
const heading=(title,desc='')=>'<div class="topline">'+b('back','‹ Назад','back',step===0?'disabled':'')+'<span>Шаг '+Math.min(step+1,6)+' из 6</span></div><div class="progressbar" aria-hidden="true">'+Array.from({length:6},(_,i)=>'<i class="'+(i<=step?'on':'')+'"></i>').join('')+'</div><h1 id="pro-heading" tabindex="-1">'+esc(title)+'</h1><p class="lead">'+esc(desc)+'</p>';
const opt=(v,l,current)=>'<option value="'+esc(v)+'" '+(current===v?'selected':'')+'>'+esc(l)+'</option>';
const select=(key,label,options)=>'<label>'+esc(label)+'<select data-config="'+key+'">'+options.map(v=>Array.isArray(v)?opt(v[0],v[1],cfg[key]):opt(v,v,cfg[key])).join('')+'</select></label>';
const inputValue=(key,value)=>Object.hasOwn(rawInputs,key)?rawInputs[key]:value;
const errorAttrs=key=>' aria-invalid="'+!!inputErrors[key]+'" aria-describedby="pro-error-'+key+(key==='pages'?' pro-pages-help':'')+'"';
const fieldError=key=>'<span class="field-error" id="pro-error-'+key+'" '+(inputErrors[key]?'':'hidden')+'>'+esc(inputErrors[key]||'')+'</span>';
const num=(key,label,min=1,max=999)=>'<label>'+esc(label)+'<input type="number" min="'+min+'" max="'+max+'" step="1" data-config="'+key+'" value="'+esc(inputValue(key,cfg[key]))+'"'+errorAttrs(key)+'>'+fieldError(key)+'</label>';
const choice=(key,values)=>'<div class="choicegrid">'+values.map(v=>{let [k,t,s]=Array.isArray(v)?v:[v,v,''];return '<button type="button" class="chip '+(cfg[key]===k?'selected':'')+'" data-set="'+key+'" data-value="'+esc(k)+'" aria-pressed="'+(cfg[key]===k)+'">'+esc(t)+(s?'<small>'+esc(s)+'</small>':'')+'</button>'}).join('')+'</div>';
function go(n){
 saveView();saveContext();step=n;message='';
 if(historyReady)pushView(n);
 render({heading:true});window.scrollTo(0,0);
}
function warn(t){message=t;render()}
// History stores navigation only; files and notes stay in memory.
function saveContext(){
 if(!active)return;
 if(contextId===null)contextId=++contextSeq;
 const previous=contexts.get(contextId);
 contexts.set(contextId,{rowId:edit??previous?.rowId??null,snapshot:{service,cfg:{...cfg},files:[...files],copies:[...copies],edit,expected,hadNotes,query,series,catalogShown,restoredCopies:[...restoredCopies],copiesNeedReview,previewIndex,rawInputs:{...rawInputs},inputErrors:{...inputErrors}}});
}
function saveView(){
 if(!historyReady)return;
 const view=views.get(viewIndex);if(view){view.focus=focusSnapshot();view.scroll=[scrollX,scrollY]}
}
function pushView(n,modal=false){
 for(const index of views.keys())if(index>viewIndex)views.delete(index);
 const reachable=new Set([...views.values()].map(v=>v.context));if(active)reachable.add(contextId);
 const discarded=[];for(const [id,c] of contexts)if(!reachable.has(id)){discarded.push(...(c.snapshot?.files||[]));contexts.delete(id)}
 const retained=new Set([...files,...cart.flatMap(r=>r.files),...[...contexts.values()].flatMap(c=>c.snapshot?.files||[])]);
 for(const file of new Set(discarded))if(!retained.has(file))M.release(file);
 const parent=viewIndex;viewIndex=++viewSeq;
 views.set(viewIndex,{step:n,context:active?contextId:null,modal,parent,focus:null,scroll:[0,0]});
 history.pushState({fmSmart432:pageKey,view:viewIndex,step:n},'');
}
function loadContext(id){
 const saved=contexts.get(id);if(!saved)return false;
 if(saved.rowId!==null&&!cart.some(r=>r.id===saved.rowId))return false;
 if(!saved.snapshot){
  const r=cart.find(r=>r.id===saved.rowId);if(!r)return false;
  saved.snapshot={service:r.service,cfg:{...r.cfg},files:[...r.files],copies:r.files.length&&r.cfg.individual?[...r.fileCopies]:r.files.map(()=>r.cfg.copies),edit:r.id,expected:r.files.length?0:r.fileCount,hadNotes:r.hadNotes,query:'',series:'',catalogShown:12,restoredCopies:r.files.length?[]:[...r.fileCopies],copiesNeedReview:!r.files.length&&r.cfg.individual&&r.fileCount>0,previewIndex:0,rawInputs:{},inputErrors:{}};
 }
 const s=saved.snapshot;
 ({service,edit,expected,hadNotes,query,series,catalogShown,copiesNeedReview,previewIndex}=s);
 cfg={...s.cfg};files=[...s.files];copies=[...s.copies];restoredCopies=[...s.restoredCopies];rawInputs={...s.rawInputs};inputErrors={...s.inputErrors};contextId=id;active=true;return true;
}
function closeZoom(){
 if(historyReady&&views.get(viewIndex)?.modal){history.back();return}
 $('#pro-mug-zoom')?.close();
}
function initHistory(){
 saveContext();historyReady=true;
 views.set(0,{step,context:active?contextId:null,modal:false,parent:null,focus:null,scroll:[scrollX,scrollY]});
 history.replaceState({fmSmart432:pageKey,view:0,step},'');
 history.scrollRestoration='manual';
 window.addEventListener('popstate',ev=>{
  if(ev.state?.fmSmart432!==pageKey||!views.has(ev.state.view)){
   if(ev.state?.fmSmart432&&Number.isInteger(ev.state.step)&&ev.state.step>=0&&ev.state.step<=5){
    step=ev.state.step;if([1,2].includes(step)&&!active)step=cart.length?3:0;
    message=recoveryNotice;render({heading:true});
   }
   return;
  }
  saveView();saveContext();$('#pro-mug-zoom')?.close();
  viewIndex=ev.state.view;const view=views.get(viewIndex);step=view.step;message='';
  if(view.context!==null&&!loadContext(view.context)&&[1,2].includes(step)){
   step=cart.length?3:0;message='Эта позиция была удалена или её изменения отменены. Сохранённая корзина доступна.';
  }
  render({focus:view.focus,heading:!view.focus});
  if(view.modal&&step===2)zoomMug(true);
  requestAnimationFrame(()=>window.scrollTo(...view.scroll));
 });
}
function leaveWarning(ev){ev.preventDefault();ev.returnValue=''}
function updateLeaveWarning(){
 const needs=files.length>0||!!cfg.notes||cart.some(r=>r.files.length||r.cfg.notes)||[...contexts.values()].some(c=>c.snapshot&&(c.snapshot.files.length||c.snapshot.cfg.notes));
 if(needs!==unloadGuard){window[needs?'addEventListener':'removeEventListener']('beforeunload',leaveWarning);unloadGuard=needs}
}
function errorKey(t){return t.dataset.fileCopies===undefined?t.dataset.config:'file-'+t.dataset.fileCopies}
function applicableError(key){
 if(key.startsWith('file-'))return service==='photos'&&cfg.individual&&Number(key.slice(5))<files.length;
 return key==='copies'?!(service==='photos'&&cfg.individual):service==='documents';
}
function hasInputErrors(){return Object.keys(inputErrors).some(applicableError)}
function updateField(t){
 const key=errorKey(t);if(!key)return;
 rawInputs[key]=t.value;let error='';
 if(t.type==='number'){
  const n=t.valueAsNumber,min=Number(t.min),max=Number(t.max);
  if(!t.value||!Number.isInteger(n)||n<min||n>max)error='Введите целое число от '+min+' до '+max+'.';
  else if(t.dataset.fileCopies!==undefined)copies[Number(t.dataset.fileCopies)]=n;else cfg[key]=n;
 }else if(key==='pages'){
  try{cfg.pages=M.config({...cfg,pages:t.value}).pages}catch(_){error='Укажите страницы, например 1,3–5. Начало диапазона не больше конца.'}
 }
 if(error)inputErrors[key]=error;else delete inputErrors[key];
 t.setAttribute('aria-invalid',String(!!error));
 const hint=document.getElementById('pro-error-'+key);if(hint){hint.textContent=error;hint.hidden=!error}
 refreshQuote();
}
function validateInputs(){
 main.querySelectorAll('input[type="number"][data-config],input[data-file-copies],input[data-config="pages"]').forEach(updateField);
 if(!hasInputErrors())return true;
 if(step!==2)go(2);
 const first=main.querySelector('[aria-invalid="true"]');
 if(first){first.focus({preventScroll:true});first.scrollIntoView({block:'center'})}
 live.textContent='Исправьте отмеченное поле. Позиция не добавлена и не изменена.';
 return false;
}
function focusSnapshot(){
 const el=document.activeElement;if(!el||!(main.contains(el)||foot.contains(el)))return null;
 const attrs=['data-action','data-id','data-index','data-service','data-set','data-value','data-route','data-config','data-file-copies'];
 const selector=el.id?'#'+CSS.escape(el.id):attrs.filter(k=>el.hasAttribute(k)).map(k=>'['+k+'="'+CSS.escape(el.getAttribute(k))+'"]' ).join('');
 if(!selector)return null;
 let range=null;try{if(typeof el.selectionStart==='number')range=[el.selectionStart,el.selectionEnd,el.selectionDirection]}catch(_){}
 return {selector,range,action:el.dataset.action,index:el.dataset.index};
}
function restoreFocus(saved,toHeading=false){
 let target=!toHeading&&saved?$(saved.selector):null;
 if(target?.disabled)target=null;
 if(!target&&!toHeading&&saved?.action==='removeFile')target=main.querySelector('[data-action="removeFile"][data-index="'+Math.max(0,Number(saved.index)-1)+'"]')||main.querySelector('#pro-files');
 if(!target&&!toHeading&&saved?.action==='delete')target=main.querySelector('[data-action="delete"]')||main.querySelector('[data-action="new"]');
 if(!target&&(toHeading||saved))target=main.querySelector('#pro-heading');
 if(target){target.focus({preventScroll:true});if(saved?.range&&!toHeading&&target.matches(saved.selector)){try{target.setSelectionRange(...saved.range)}catch(_){}}}
}
function selectionSummary(kind,c){
 if(kind==='id'){const f=M.idFormats[c.idFormat];return f[0]+' · '+f[1]+' шт. в комплекте · '+c.copies+' компл. · '+money(M.prices.id450)+' за комплект'}
 if(kind==='photos')return [c.format.replace('x','×')+' см',c.paper,c.method,c.framing,c.individual?'Количество для каждого фото':c.copies+' экз. каждого фото'].join(' · ');
 if(kind==='documents')return [c.docFormat,c.color,c.sides,c.scale,c.copies+' экз.',c.pages?'Страницы '+c.pages:'Все страницы'].join(' · ');
 if(kind==='mugs'){const m=M.item(c.sku);return m?m.name+' · '+(m.price===null?'Цену уточним':money(m.price)):'Модель выберете на следующем шаге'}
 return M.labels[kind];
}
function entryPanel(){
 if(!pendingEntry)return '';
 const c={...M.def(),...pendingEntry.cfg};
 return '<section class="panel entry-conflict" id="pro-entry-conflict" aria-labelledby="entry-title"><h2 id="entry-title">Сохранить текущий заказ?</h2><p>Вы открыли: <b>'+esc(M.labels[pendingEntry.service])+'</b>. '+esc(selectionSummary(pendingEntry.service,c))+'.</p><p>Текущая корзина и настройки сохранены.</p>'+b('entryContinue','Продолжить текущий заказ','primary')+(draftBroken?'<p class="fine">Сначала решите, сохранить ли прежний черновик.</p>':active?b('entrySaveAdd','Сохранить текущую позицию и добавить услугу','secondary')+b('entryDiscardAdd','Отказаться от несохранённых изменений и добавить','textbutton'):b('entryAdd','Добавить выбранную услугу','secondary'))+'</section>';
}
function applyEntry(entry){
 let next;try{next=M.config({...M.def(),...entry.cfg})}catch(e){warn(e.message);return false}
 clearCurrent();active=true;service=entry.service;cfg=next;pendingEntry=null;go(1);return true;
}
function consumeEntry(){
 let entry;try{entry=window.FMEntry?.consume()}catch(_){entry={error:'Не удалось проверить параметры перехода.'}}
 if(!entry)return false;
 if(entry.error){warn(entry.error);return true}
 if(cart.length||active||draftBroken||busy){pendingEntry=entry;render();return true}
 try{applyEntry(entry)}catch(e){warn(e.message)}return true;
}
function allowDiscard(){return !active||window.confirm('Отменить несохранённые изменения? Корзина сохранится.')}
function row(){return {id:edit??seq+1,service,cfg:{...cfg},files:[...files],fileCount:files.length||expected,fileCopies:cfg.individual?[...copies]:[],hadNotes:hadNotes&&!cfg.notes}}
function remember(){
 if(draftBroken)return;
 try{
  const saved=M.draft(cart);let pending=null;
  if(active){
   const r=row();r.fileCount=expected||files.length;
   if(r.cfg.individual)r.fileCopies=Array.from({length:r.fileCount},(_,i)=>copies[i]??restoredCopies[i]??r.cfg.copies);
   const current={active:M.draft([r],true).rows[0],edit};
   if(service==='mugs'&&!cfg.sku){pending=current;saved.mugPending=true}else Object.assign(saved,current);
  }
  const raw=JSON.stringify(saved);
  // 4.3 removes the marker when saving: never revive its discarded mug choice.
  if(pending)sessionStorage.setItem(mugDraftKey,JSON.stringify({...pending,base:raw}));
  sessionStorage.setItem(M.key,raw);if(!pending)sessionStorage.removeItem(mugDraftKey);
 }catch(_){message='Черновик не сохранился. Не закрывайте страницу.'}
}
function clearCurrent(keepHistory=false){
 if(contextId!==null&&!keepHistory){const c=contexts.get(contextId);if(c?.rowId!==null&&c?.rowId!==undefined)c.snapshot=null;else contexts.delete(contextId)}
 for(const f of files)if(!cart.some(r=>r.files.includes(f)))M.release(f);
 files=[];copies=[];expected=0;edit=null;hadNotes=false;cfg=M.def();query='';series='';catalogShown=12;active=false;restoredCopies=[];copiesNeedReview=false;previewIndex=0;rawInputs={};inputErrors={};contextId=null;
}
function totalBytes(current=files,rowId=edit){return [...new Set([...current,...cart.filter(r=>r.id!==rowId).flatMap(r=>r.files)])].reduce((n,f)=>n+f.size,0)}
function hero(key,title,amount,sub){
 return '<div class="hero"><div><small>'+esc(title)+'</small><strong>'+esc(amount)+'</strong><span>'+esc(sub)+'</span></div><div class="art '+key+'" aria-hidden="true"></div></div>';
}
function chooseScreen(){
 return heading('Что изготовим?','Выберите услугу, добавьте файлы и получите предварительный расчёт.')+
 '<div class="servicegrid">'+Object.entries(services).map(([k,a])=>'<button class="servicecard" type="button" data-service="'+k+'"><img class="serviceillustration" src="service-'+k+'.webp" width="480" height="320" loading="lazy" decoding="async" alt="" aria-hidden="true"><b>'+esc(a[0])+'</b><small>'+esc(a[1])+'</small></button>').join('')+'</div><p class="fine">Иллюстрации услуг. Модель изделия выбирается в каталоге.</p>'+
 '<div class="panel"><b>Ваш заказ</b><p>Позиций в корзине: '+cart.length+'</p>'+b('cart','Открыть корзину','primary')+'</div>';
}
function duplicate(f){return !!f.hash&&files.filter(x=>x.hash===f.hash).length>1}
function fileList(){
 return files.map((f,i)=>{
  const q=M.quality(f,service,cfg);
  return '<div class="filecard"><div class="thumb">'+(f.url?'<img src="'+esc(f.url)+'" alt="Предпросмотр файла">':'<b>'+esc(f.ext.toUpperCase())+'</b>')+'</div><div class="fileinfo"><b>'+esc(f.file.name)+'</b><small>'+Math.ceil(f.size/1024)+' КиБ</small><span class="'+q.severity+'">'+esc(q.text)+'</span>'+(duplicate(f)?'<span class="warn">Совпадают байты; обе копии сохранены</span>':'')+(service==='photos'&&cfg.individual?'<label>Экземпляров<input type="number" min="1" max="999" step="1" data-file-copies="'+i+'" aria-label="Количество экземпляров: '+esc(f.file.name)+'" value="'+esc(inputValue('file-'+i,copies[i]))+'"'+errorAttrs('file-'+i)+'>'+fieldError('file-'+i)+'</label>':'')+'</div>'+b('removeFile','×','remove','data-index="'+i+'" aria-label="Убрать файл: '+esc(f.file.name)+'"')+'</div>';
 }).join('');
}
function fileScreen(){
 return heading(service==='mugs'?'Выберите кружку и фото':'Добавьте файлы',service==='mugs'?'Фото можно добавить позже. Сначала можно выбрать модель.':M.labels[service])+
 '<div class="selection-summary"><b>'+esc(selectionSummary(service,cfg))+'</b>'+b('editParams',service==='mugs'?'Выбрать кружку':'Изменить параметры','textbutton')+'</div><p class="notice" id="pro-file-handoff">При отправке через AGFA файлы потребуется выбрать повторно. В мессенджере прикрепите их к сообщению.</p>'+
 (expected&&files.length!==expected?'<p class="notice">В черновике было '+expected+' файл(ов). Выберите их заново: содержимое не сохранялось.</p>'+b('acceptCount','Подтвердить новое число файлов','secondary'):'')+
 (hadNotes&&!cfg.notes?'<p class="notice">Свободные пожелания не сохранялись. Введите их повторно в параметрах.</p>':'')+
 '<label class="picker">↑<b>'+(files.length?'Добавить ещё файлы':'Выбрать файлы')+'</b><small id="pro-file-limits">До 10 · 25 МиБ каждый · 100 МиБ всего. JPG, PNG, WebP, HEIC/HEIF, PDF, DOCX, XLSX.</small><input type="file" id="pro-files" multiple aria-describedby="pro-file-limits pro-file-handoff pro-file-state" accept=".jpg,.jpeg,.png,.webp,.heic,.heif,.pdf,.docx,.xlsx"></label><p class="file-state" id="pro-file-state">Сейчас в позиции: '+files.length+' файл(ов). '+(files.length?'Они показаны ниже. Выбор выше добавляет новые файлы.':'')+'</p>'+
 '<div class="filelist">'+fileList()+'</div><p class="fine">Файлы анализируются на вашем устройстве. Совпадающие снимки не удаляются автоматически.</p>';
}
function catalogScreen(){
 const rows=M.catalog().filter(x=>(!series||x.series===series)&&M.matchesProduct(x,query));
 const picked=M.item(cfg.sku),img=x=>x.image?'<img loading="lazy" decoding="async" src="../../'+esc(x.image)+'" alt="'+esc(x.name)+'">':'<span class="noimage">Фотография модели пока недоступна</span>';
 return (picked?'<section class="panel mugchosen selected" aria-label="Выбранная кружка">'+(picked.image?b('zoomMug',img(picked),'mug-photo','aria-label="Увеличить фотографию выбранной кружки"'):img(picked))+'<div><small>Ваш выбор</small><h2>'+esc(picked.name)+'</h2><p>Серия: '+esc(picked.series)+'<br>'+esc(M.productColor(picked))+' · '+esc(picked.sku?'Арт. '+picked.sku:'Без артикула')+'</p><strong>'+esc(picked.price===null?'Цену уточним':money(picked.price))+'</strong><a class="textbutton" href="'+esc(M.productURL(picked))+'" target="_blank" rel="noopener noreferrer">Страница модели</a></div></section>':'<div class="panel"><h2>Выберите свою кружку</h2><p>Модель и цена появятся после вашего выбора.</p></div>')+
 '<label>Поиск модели<input id="mug-search" type="search" value="'+esc(query)+'" maxlength="80" placeholder="Название, цвет, артикул"></label>'+
 '<label>Серия<select id="mug-series">'+opt('','Все серии (31)',series)+[...new Set(M.catalog().map(x=>x.series))].map(x=>opt(x,x,series)).join('')+'</select></label><p class="catalog-count" id="mug-count" role="status">Показано '+Math.min(catalogShown,rows.length)+' из '+rows.length+' моделей</p>'+
 (query||series?b('clearMugFilters','Сбросить поиск и серию','textbutton'):'')+
 '<div class="servicegrid" id="mug-products">'+rows.slice(0,catalogShown).map(x=>'<button type="button" class="servicecard product '+(cfg.sku===M.skuKey(x)?'selected':'')+'" data-set="sku" data-value="'+esc(M.skuKey(x))+'" aria-pressed="'+(cfg.sku===M.skuKey(x))+'">'+img(x)+'<b>'+esc(x.name)+'</b><small>'+esc(M.productColor(x))+' · '+esc(x.sku?'Арт. '+x.sku:'Без артикула')+'</small><strong>'+esc(x.price===null?'Цену уточним':money(x.price))+'</strong></button>').join('')+'</div>'+
 (rows.length>catalogShown?b('showMoreMugs','Показать ещё '+Math.min(12,rows.length-catalogShown),'secondary'):rows.length?'':'<p class="notice">Таких моделей не найдено. Попробуйте другое название, цвет или артикул.</p>');
}
function zoomMug(fromHistory=false){
 const m=M.item(cfg.sku);if(!m?.image)return;
 if($('#pro-mug-zoom'))return;
 if(historyReady&&!fromHistory){saveView();saveContext();pushView(step,true)}
 const opener=document.activeElement,dialog=document.createElement('dialog');dialog.id='pro-mug-zoom';dialog.className='product-zoom';dialog.setAttribute('aria-labelledby','pro-zoom-title');
 dialog.innerHTML=b('closeZoom','Закрыть','secondary','autofocus')+'<h2 id="pro-zoom-title">'+esc(m.name)+'</h2><p>'+esc(M.productColor(m))+' · '+esc(m.sku?'Арт. '+m.sku:'Без артикула')+'</p><img src="../../'+esc(m.image)+'" alt="'+esc(m.name)+'"><strong>'+esc(m.price===null?'Цену уточним':money(m.price))+'</strong>';
 dialog.addEventListener('cancel',ev=>{ev.preventDefault();closeZoom()});
 dialog.addEventListener('close',()=>{dialog.remove();if(opener?.isConnected)opener.focus({preventScroll:true})},{once:true});
 main.append(dialog);dialog.showModal();
}
function quoteMarkup(){
 if(hasInputErrors())return '<p class="notice">Исправьте отмеченные поля, чтобы рассчитать стоимость и сохранить позицию.</p>';
 try{const q=M.quote(row());return '<div class="quote">Предварительная стоимость<strong>'+esc(price(q))+'</strong><small>'+esc(q.detail)+'</small></div>'}
 catch(_){return '<p class="notice" id="pro-selection-help">'+(service==='mugs'&&!cfg.sku?'Выберите модель кружки, чтобы добавить её в корзину.':'Проверьте параметры заказа.')+'</p>'}
}
function refreshQuote(){
 // Keep inputs and pending Tab/click targets stable.
 remember();const slot=main.querySelector('#pro-quote-slot');if(slot)slot.innerHTML=quoteMarkup();live.textContent=message;
}
function params(){
 let h=heading('Настройте заказ',M.labels[service])+b('editFiles','Добавить или заменить файлы','textbutton');
 if(service==='photos'){
  h+=hero('photo','Выбранный формат',cfg.format.replace('x','×')+' см',cfg.paper+' · '+cfg.method)+'<h2>Размер фото</h2>'+choice('format',[['10x15','10×15','см'],['15x21','15×21','см'],['21x30','21×30','см']])+'<h2>Бумага</h2>'+choice('paper',M.enums.paper)+'<h2>Способ печати</h2>'+choice('method',M.enums.method)+'<h2>Размещение</h2>'+choice('framing',[['Целиком с полями','Целиком','с полями'],['По формату с обрезкой','По формату','с обрезкой']])+'<label class="check"><input type="checkbox" data-config="individual" '+(cfg.individual?'checked':'')+'>Индивидуальное количество каждого фото</label>'+(cfg.individual?'':num('copies','Экземпляров каждого фото'));
 }else if(service==='id'){
  h+=hero('id','Стоимость комплекта','450 ₽','Из вашего снимка, без новой съёмки')+'<h2>Комплект</h2>'+choice('idFormat',Object.entries(M.idFormats).map(([k,v])=>[k,v[0],v[1]+' шт.']))+num('copies','Комплектов')+'<p class="notice">Прямой взгляд, ровные плечи, мягкий свет, без фильтров. Для паспорта РФ — без изменения внешности. Новая съёмка в FotoMag отдельно: 750 / 850 ₽.</p>';
 }else if(service==='documents'){
  h+=select('docFormat','Бумага',M.enums.docFormat)+select('color','Цветность',M.enums.color)+select('sides','Стороны',M.enums.sides)+select('scale','Масштаб',M.enums.scale)+'<label>Страницы<input data-config="pages" value="'+esc(inputValue('pages',cfg.pages))+'" maxlength="80" placeholder="Например, 1,3–5"'+errorAttrs('pages')+'>'+fieldError('pages')+'<small id="pro-pages-help">Пусто — все страницы.</small></label>'+num('copies','Экземпляров каждого документа')+num('lam','Ламинация '+cfg.docFormat+' (листов)',0)+'<small>'+(cfg.docFormat==='A4'?money(M.prices.lamA4)+' за лист':'A3 — цену уточним')+'</small>';
 }else if(service==='mugs'){h+=catalogScreen()+num('copies','Количество кружек')+(files.some(f=>f.url)?'<div class="panel"><b>Фото для нанесения</b><div class="mugmock"><img src="'+esc(files.find(f=>f.url).url)+'" alt="Демонстрация фотографии"></div><small>Схема области нанесения, не производственный макет.</small></div>':'')}
 else if(service==='gifts'){h+=select('gift','Изделие',[['','Выберите изделие'],...M.gifts()])+num('copies','Количество')}
 else h+=num('copies','Количество');
 if((service==='photos'||service==='id')&&files.some(f=>f.url)){
  if(!files[previewIndex]?.url)previewIndex=files.findIndex(f=>f.url);
  h+='<section class="panel" aria-labelledby="preview-title"><h2 id="preview-title">Предпросмотр печати</h2><p id="preview-file-label">Файл '+(previewIndex+1)+' из '+files.length+': '+esc(files[previewIndex].file.name)+'</p><div class="preview-picker" role="group" aria-label="Выбор исходника для предпросмотра">'+files.map((f,i)=>f.url?b('previewFile',String(i+1),'chip '+(i===previewIndex?'selected':''),'data-index="'+i+'" aria-pressed="'+(i===previewIndex)+'" aria-label="Показать файл '+(i+1)+': '+esc(f.file.name)+'"'):'').join('')+'</div><canvas id="crop-preview" width="300" height="300" aria-label="Предварительный вид отпечатка" aria-describedby="preview-file-label preview-help"></canvas><p class="fine" id="preview-help">'+(service==='photos'?'Общее размещение для всех снимков: '+esc(cfg.framing)+'. ':'')+'Белые поля или центральная обрезка. Это предварительная схема; исходные изображения и количество экземпляров не меняются.</p></section>';
 }
 if(service==='photos'&&cfg.individual&&copiesNeedReview){h+='<p class="notice">Количество восстановлено по прежнему порядку. Сверьте его с заново выбранными фотографиями.</p>'+b('confirmCopies','Подтверждаю соответствие количества снимкам','secondary')}
 h+='<div class="filelist">'+fileList()+'</div><label>Пожелания (по желанию)<textarea data-config="notes" maxlength="500" rows="3" placeholder="Комментарий сотруднику">'+esc(cfg.notes)+'</textarea></label>';
 h+='<div id="pro-quote-slot">'+quoteMarkup()+'</div>';
 return h;
}
function cardLine(r,i,editable){
 const q=M.quote(r),m=r.service==='mugs'?M.item(r.cfg.sku):null;
 const label='позицию '+(i+1)+': '+(m?m.name:M.labels[r.service]);
 return '<article class="cartline">'+(m?(m.image?'<img src="../../'+esc(m.image)+'" alt="">':'<div class="noimage mini">Нет фото</div>'):'<span class="cartmark">'+(i+1)+'</span>')+'<div><h3>'+esc(M.labels[r.service])+'</h3><p>'+esc(q.detail)+'</p>'+(m?'<small>Серия: '+esc(m.series)+'</small><a class="textbutton" href="'+esc(M.productURL(m))+'" target="_blank" rel="noopener noreferrer">Страница модели</a>':'')+'<small>Файлов: '+r.fileCount+(r.files.length!==r.fileCount?' · выбрать заново':'')+(r.hadNotes&&!r.cfg.notes?' · восстановить пожелания':'')+'</small><strong>'+esc(price(q))+'</strong>'+(editable?'<div class="actions">'+b('edit','Изменить','secondary','data-id="'+r.id+'" aria-label="Изменить '+esc(label)+'"')+b('delete','Удалить','secondary','data-id="'+r.id+'" aria-label="Удалить '+esc(label)+'"')+'</div>':'')+'</div></article>';
}
function cartScreen(){
 const t=M.totals(cart);
 return heading('Ваша корзина','Все услуги в одном предварительном заказе.')+'<div class="quote">Предварительная сумма<strong>'+esc(price(t))+'</strong><small>'+cart.length+' позиций · итог подтвердит сотрудник</small></div>'+
 cart.map((r,i)=>cardLine(r,i,true)).join('')+(!cart.length?'<p>Пока нет позиций.</p>':'')+b('new','+ Добавить услугу','secondary')+'<p class="fine">Смешанный заказ передаётся сотруднику как единое техническое задание, без автоматического создания нескольких заявок.</p>';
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
 const routes=p.mode==='direct'?['direct','human','bot']:['human','bot'];
 if(!routes.includes(channel))channel=routes[0];
 const text='<label>Готовое описание<textarea id="pro-order-text" readonly rows="9">'+esc(M.orderText(cart))+'</textarea></label>'+b('copy','1. Скопировать задание','secondary');
 return heading('Выберите способ','Выберите способ передачи. Оплата после согласования стоимости.')+
 (p.mode==='direct'?'':'<p class="notice">'+esc(p.reason)+' Ничего ещё не отправлено.</p>')+
 '<div class="routegrid">'+routes.map(k=>'<button type="button" class="chip '+(channel===k?'selected':'')+'" data-route="'+k+'" aria-pressed="'+(channel===k)+'">'+({direct:'Файлы в AGFA',human:'Сотрудник',bot:'Бот'}[k])+'</button>').join('')+'</div>'+
 (channel==='direct'?'<div class="panel"><h2>Через форму FotoMag</h2><p>Прямая загрузка работает в сети AGFA. Передаются только параметры. Вложения выберите заново и проверьте итоговое количество.</p>'+b('transfer','Открыть форму в AGFA','primary',!opened?'':'disabled')+(opened?'<p class="notice">Форма уже открывалась. Проверьте предыдущую вкладку и квитанцию.</p>'+b('reopen','Предыдущая заявка проверена — разрешить переход','secondary'):'')+'</div>'+text:'<div class="panel"><h2>'+ (channel==='human'?'Передать сотруднику':'Бот FotoMag')+'</h2><p>Скопируйте полное задание, откройте канал и прикрепите файлы вручную.</p>'+text+'<h3>2. Откройте канал и отправьте задание</h3>'+channelLinks(channel)+'<p class="fine">Открытие канала и копирование текста не подтверждают приём заявки. Дождитесь ответа сотрудника или бота.</p></div>');
}
function drawPreview(){
 const c=$('#crop-preview'),f=files[previewIndex];
 if(!c||!f)return;const q=M.quality(f,service,cfg),mm=q.mm;if(!mm)return;
 const scale=Math.min(300/mm[0],300/mm[1]);c.width=Math.round(mm[0]*scale);c.height=Math.round(mm[1]*scale);
 const ctx=c.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);
 const im=new Image();im.onload=()=>{if(!c.isConnected)return;const ratio=(q.fit?Math.min:Math.max)(c.width/im.naturalWidth,c.height/im.naturalHeight);ctx.drawImage(im,(c.width-im.naturalWidth*ratio)/2,(c.height-im.naturalHeight*ratio)/2,im.naturalWidth*ratio,im.naturalHeight*ratio)};im.src=f.url;
}
function render(options={}){
 const saved=options.focus||focusSnapshot();
 main.innerHTML=[chooseScreen,fileScreen,params,cartScreen,review,send][step]();
 if(message)main.insertAdjacentHTML('afterbegin','<p class="notice">'+esc(message)+'</p>');
 if(pendingEntry)main.insertAdjacentHTML('afterbegin',entryPanel());
 if(draftBroken)main.insertAdjacentHTML('afterbegin','<div class="notice">Сохранённый черновик не удалось проверить. Он не перезаписан. '+b('clearBroken','Начать новый черновик','secondary')+'</div>');
 const needsMug=service==='mugs'&&!M.item(cfg.sku);
 foot.hidden=false;foot.innerHTML=step===0?b('cart','Корзина · '+cart.length,'primary'):step===1?b('params',service==='mugs'?'Выбрать кружку':'Далее · параметры','primary',busy?'disabled':''):step===2?b('saveRow',edit!==null?'Сохранить изменения':'Добавить в корзину','primary',(busy||needsMug?'disabled':'')+(needsMug?' aria-describedby="pro-selection-help"':'')):step===3?b('review','Проверить заказ','primary',cart.length?'':'disabled'):step===4?b('send','Выбрать способ передачи','primary',cart.length?'':'disabled'):'<p>FotoMag · Ваш лучший кадр</p>';
 if(step===2)drawPreview();
 if(!busy){remember();saveContext();updateLeaveWarning()}
 main.setAttribute('aria-busy',String(busy));
 if(busy)main.querySelectorAll('button,input,select,textarea').forEach(x=>x.disabled=true);
 live.textContent=message||(pendingEntry?'Новая услуга ожидает вашего выбора. Текущая работа сохранена.':'');
 restoreFocus(saved,options.heading===true);
}
async function addFiles(list){
 if(busy)return;saveContext();const target=contextId,targetFiles=[...files],targetCopies=[...copies],defaultCopies=cfg.copies,previousCopies=[...restoredCopies],reviewCopies=copiesNeedReview;
 busyFocus=focusSnapshot();busy=true;message='Проверяем файлы на устройстве…';render();
 const rejected=[];let added=0;
 try{
 for(const f of list){
  if(targetFiles.length>=10||totalBytes(targetFiles,contexts.get(target)?.rowId??null)+f.size>100*1024*1024){rejected.push(f.name+': превышен лимит');continue}
  try{
   const a=await M.analyze(f),saved=contexts.get(target)?.snapshot;
   if(!saved){M.release(a);break}
   targetFiles.push(a);targetCopies.push(reviewCopies?(previousCopies[targetFiles.length-1]??defaultCopies):defaultCopies);saved.files=[...targetFiles];saved.copies=[...targetCopies];
   if(contextId===target){files=[...targetFiles];copies=[...targetCopies]}added++;
  }catch(e){rejected.push(f.name+': '+e.message)}
 }
 // Keep expected count until explicit acceptance.
 }finally{busy=false;const count=targetFiles.length+cart.filter(r=>r.id!==contexts.get(target)?.rowId).reduce((n,r)=>n+r.files.length,0);message='Добавлено файлов: '+added+'. В исходной позиции: '+targetFiles.length+'. Всего выбрано в заказе: '+count+'.'+(rejected.length?' '+rejected.join('; '):'');render({focus:contextId===target?busyFocus:null,heading:contextId!==target});busyFocus=null}
}
function saveRow(openCart=true){
 if(!validateInputs())return false;
 try{
  cfg=M.config(cfg);
  if(['photos','id','documents'].includes(service)&&!files.length)throw Error('Сначала добавьте исходные файлы.');
  if(expected&&files.length!==expected)throw Error('Восстановите прежнее число файлов или подтвердите новое число на экране файлов.');
  if(files.some(f=>f.bad))throw Error('Повреждённый файл необходимо заменить.');
  if(totalBytes()>100*1024*1024)throw Error('В заказе до 100 МиБ. Удалите лишние файлы.');
  if(service==='photos'&&cfg.individual&&copiesNeedReview)throw Error('Подтвердите соответствие восстановленного количества каждому снимку.');
  if(service==='gifts'&&!cfg.gift)throw Error('Выберите изделие.');
  if(service==='mugs'&&!M.item(cfg.sku))throw Error('Сначала выберите модель кружки.');
  if(cart.length>=30&&edit===null)throw Error('В корзине максимум 30 позиций.');
  const r=row();M.quote(r);
  if(edit!==null){const i=cart.findIndex(x=>x.id===edit);if(i<0)throw Error('Позиция уже удалена из корзины.');const old=cart[i];cart[i]=r;for(const f of old.files)if(!r.files.includes(f))M.release(f)}
  else{r.id=++seq;cart.push(r)}
  if(service==='mugs')catalogViews.set(r.id,{query,series,catalogShown});
  saveContext();if(contextId!==null)contexts.set(contextId,{rowId:r.id,snapshot:null});
  for(const c of contexts.values())if(c.rowId===r.id)c.snapshot=null;
  files=[];clearCurrent(true);remember();if(openCart)go(3);return true;
 }catch(e){warn(e.message);return false}
}
function editRow(id){
 const r=cart.find(x=>x.id===id);if(!r)return;
 if(edit===id){go(files.length||!expected?2:1);return}
 if(!allowDiscard())return;
 clearCurrent();contextId=[...contexts].find(([,c])=>c.rowId===r.id)?.[0]??++contextSeq;
 contexts.set(contextId,{rowId:r.id,snapshot:null});loadContext(contextId);go(files.length||!expected?2:1);
 if(service==='mugs'&&catalogViews.has(r.id)){({query,series,catalogShown}=catalogViews.get(r.id));render()}
}
function removeRow(id){
 const r=cart.find(x=>x.id===id);if(!r)return;
 if(edit===id){if(!allowDiscard())return;clearCurrent()}
 cart=cart.filter(x=>x.id!==id);for(const f of r.files)if(!files.includes(f)&&!cart.some(x=>x.files.includes(f)))M.release(f);
 for(const [key,c] of contexts)if(c.rowId===id)contexts.delete(key);
 catalogViews.delete(id);
 remember();render();
}
document.addEventListener('change',ev=>{
 const t=ev.target;
 if(t.id==='pro-files'){void addFiles(Array.from(t.files));return}
 if(t.id==='mug-series'){series=t.value;catalogShown=12;render();return}
 if(t.dataset.fileCopies!==undefined){updateField(t);return}
 if(t.dataset.config){
  const k=t.dataset.config;if(k==='notes'){cfg.notes=t.value.slice(0,500);remember();return}
  if(t.type==='number'||k==='pages'){updateField(t);return}
  cfg[k]=t.type==='checkbox'?t.checked:t.value;if(k==='individual'&&cfg.individual)copies=files.map((_,i)=>copies[i]||cfg.copies);render();
 }
});
function searchMugs(t){query=t.value.slice(0,80);catalogShown=12;render();live.textContent=main.querySelector('#mug-count')?.textContent||''}
document.addEventListener('input',ev=>{
 if(ev.target.id==='mug-search'&&!ev.isComposing){searchMugs(ev.target);return}
 if(ev.target.matches('input[type="number"][data-config],input[data-file-copies],input[data-config="pages"]')){updateField(ev.target);return}
 if(ev.target.dataset.config==='notes'){cfg.notes=ev.target.value.slice(0,500);remember();updateLeaveWarning()}
});
document.addEventListener('keydown',ev=>{
 if(ev.key==='Enter'&&!ev.isComposing&&ev.target.matches('input[type="number"][data-config],input[data-file-copies],input[data-config="pages"]')){ev.preventDefault();if(step===2)saveRow();else validateInputs()}
});
document.addEventListener('compositionend',ev=>{if(ev.target.id==='mug-search')searchMugs(ev.target)});
document.addEventListener('click',async ev=>{
 if(ev.target.closest('.channel-link')){live.textContent='Канал открывается. Прикрепите файлы и отправьте задание самостоятельно. Заявка ещё не принята.';return}
 const t=ev.target.closest('button');if(!t||t.disabled||busy)return;
 if(t.dataset.service){if(service===t.dataset.service){active=true;go(1);return}if(!allowDiscard())return;clearCurrent();active=true;service=t.dataset.service;go(1);return}
 if(t.dataset.set){if(t.dataset.set==='sku'&&!M.item(t.dataset.value))return;cfg[t.dataset.set]=t.dataset.value;render();return}
 if(t.dataset.route){channel=t.dataset.route;render();return}
 const a=t.dataset.action,id=Number(t.dataset.id);
 switch(a){
 case 'back':{const view=views.get(viewIndex);if(view?.parent!==null&&view?.parent!==undefined)history.back();else if(step===1)go(0);else if(step===2)go(1);else if(step===3)go(0);else if(step===4)go(3);else if(step===5)go(4);break}
 case 'new':if(allowDiscard()){clearCurrent();go(0)}break;
 case 'cart':case 'returnCart':go(3);break;
 case 'params':case 'editParams':go(2);break;
 case 'editFiles':go(1);break;
 case 'saveRow':saveRow();break;
 case 'entryContinue':pendingEntry=null;render();break;
 case 'entryAdd':if(pendingEntry&&!active&&!draftBroken)applyEntry(pendingEntry);break;
 case 'entrySaveAdd':if(pendingEntry&&!draftBroken&&saveRow(false))applyEntry(pendingEntry);break;
 case 'entryDiscardAdd':if(pendingEntry&&!draftBroken&&allowDiscard())applyEntry(pendingEntry);break;
 case 'showMoreMugs':{const before=catalogShown;catalogShown+=12;render();const next=main.querySelectorAll('#mug-products [data-set="sku"]')[before];next?.focus({preventScroll:true});next?.scrollIntoView({block:'nearest'});break}
 case 'clearMugFilters':query='';series='';catalogShown=12;render({focus:{selector:'#mug-search',range:[0,0,'none']}});break;
 case 'zoomMug':zoomMug();break;
 case 'closeZoom':closeZoom();break;
 case 'previewFile':{const i=Number(t.dataset.index);if(files[i]?.url){previewIndex=i;render();live.textContent=$('#preview-file-label')?.textContent||''}break}
 case 'edit':editRow(id);break;
 case 'delete':removeRow(id);break;
 case 'removeFile':{const i=Number(t.dataset.index),f=files[i];if(f&&!cart.some(r=>r.files.includes(f)))M.release(f);files.splice(i,1);copies.splice(i,1);if(copiesNeedReview)restoredCopies.splice(i,1);for(const map of [rawInputs,inputErrors]){const old={...map};Object.keys(map).filter(k=>k.startsWith('file-')).forEach(k=>delete map[k]);for(let j=0;j<files.length;j++){const from='file-'+(j>=i?j+1:j);if(Object.hasOwn(old,from))map['file-'+j]=old[from]}}if(previewIndex>=i)previewIndex=Math.max(0,previewIndex-1);message='Файл удалён. В позиции осталось: '+files.length+'.';render();break}
 case 'acceptCount':expected=0;render();break;
 case 'confirmCopies':if(files.length&&(!expected||files.length===expected)&&validateInputs()){copiesNeedReview=false;restoredCopies=[];render()}else if(!files.length||expected&&files.length!==expected)warn('Сначала восстановите файлы.');break;
 case 'review':go(4);break;
 case 'send':channel=M.transferable(cart).mode==='direct'?'direct':'human';go(5);break;
 case 'copy':{const ta=$('#pro-order-text');ta.focus();ta.select();try{await navigator.clipboard.writeText(ta.value);message='Задание скопировано. Оно не отправлено.'}catch(_){message='Текст выделен; скопируйте его вручную.'}render();const area=$('#pro-order-text');area?.focus();area?.select();break}
 case 'reopen':{try{sessionStorage.removeItem('fotomag.smart.opened.43');render()}catch(_){warn('Браузер ограничивает доступ к черновику.')}break}
 case 'transfer':{try{const p=M.transferable(cart);if(p.mode!=='direct')throw Error(p.reason);if(handoffOpened())throw Error('Сначала проверьте ранее открытую форму.');const url=FMTransfer.makeURL(cart);sessionStorage.setItem('fotomag.smart.opened.43','1');if(location.origin==='https://fotomag-izhevsk.dynv6.net:8443'){location.assign(url)}else{window.open(url,'_blank','noopener,noreferrer');message='Форма AGFA открывается отдельно. Если недоступна, воспользуйтесь вкладкой «Сотрудник» или «Бот».';render()}}catch(e){warn(e.message)}break}
 case 'clearBroken':{if(!window.confirm('Удалить непроверенный черновик и начать новый? Это действие не отменяет отправленные заявки.'))break;try{sessionStorage.removeItem(M.key);draftBroken=false;remember();render()}catch(_){warn('Хранилище недоступно')}break}
 }
});
async function start(){
 try{
  const [a,b]=await Promise.all([fetch('../../assets/mug-catalog.json',{cache:'no-store'}),fetch('../../souvenirs.html',{cache:'no-store'})]);if(!a.ok||!b.ok)throw Error('Справочники недоступны');
  const j=await a.json(),doc=new DOMParser().parseFromString(await b.text(),'text/html');M.setCatalog(j.items,[...doc.querySelectorAll('input[name=gift]')].map(e=>e.value));
  try{
   const saved=sessionStorage.getItem(M.key);
   let pending=sessionStorage.getItem(mugDraftKey);
   if(saved){
    const restored=M.restore(saved),raw=JSON.parse(saved);
    if(raw.mugPending&&pending){const p=JSON.parse(pending);if(p.base===saved&&p.active?.service==='mugs'&&p.active.cfg?.sku===''){Object.assign(raw,p);pending=null}}
    const current=raw.active?M.restore(JSON.stringify({version:2,rows:[raw.active]}),true)[0]:null;
    if(current&&raw.edit!==null&&!restored.some(r=>r.id===raw.edit))throw Error('Редактируемая позиция не найдена');
    cart=restored;seq=Math.max(0,...cart.map(x=>x.id));step=cart.length?3:0;
    message=cart.length?recoveryNotice:'';
    if(current){active=true;service=current.service;cfg=current.cfg;expected=current.fileCount;hadNotes=current.hadNotes;edit=raw.edit;restoredCopies=cfg.individual?[...current.fileCopies]:[];copiesNeedReview=cfg.individual&&expected>0;step=1;message=recoveryNotice}
   }
   if(pending)message+=' Незавершённый выбор кружки задайте заново.';
  }catch(_){draftBroken=true}
  const safeCfg=c=>{const {notes,...safe}=c;return safe};
  window.FMProState=Object.freeze({read:()=>({step,active,service,cfg:safeCfg(cfg),edit,fileCount:expected||files.length,actualFiles:files.length,copies:[...copies],query,series,catalogShown,draftBroken,pendingEntry:pendingEntry?{service:pendingEntry.service,cfg:{...pendingEntry.cfg}}:null,cart:cart.map(r=>({id:r.id,service:r.service,cfg:safeCfg(r.cfg),fileCount:r.fileCount,actualFiles:r.files.length,fileCopies:[...r.fileCopies]})),total:M.totals(cart)})});
  if(!consumeEntry())render();
  initHistory();
  window.addEventListener('hashchange',consumeEntry);
 }catch(e){main.textContent='Smart Order остановлен: '+e.message;foot.hidden=true}
}
void start();
})();
