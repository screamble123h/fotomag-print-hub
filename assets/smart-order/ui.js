(() => {
'use strict';
const zn="<div class=\"quote\">Предварительная стоимость<strong>",zq="<button type=\"button\" class=\"chip ",zr="<div class=\"filelist\">",zs="</h1><p class=\"lead\">",zt="<p class=\"notice\">",zv="</b><small>",zw="</strong><small>",zx="Целиком с полями",zy="removeFile",zz="entryDiscardAdd",z10="clearMugFilters",z11="afterbegin",z12="#pro-order-text",z13="</span>",z14="Выбрать кружку",z16="Экземпляров: ",z17=" · Ламинация ",z19="human",z1i="Количество",z1p="Глянцевая",z1r="ВКонтакте",z1x="Арт. ",z1z="‹ Назад",z24="Матовая";
const z0="input[type=\"number\"][data-config],input[data-file-copies],input[data-config=\"pages\"]",z1="secondary",z2="photos",z3="</div>",z4="documents",z5="\" aria-pressed=\"",z6="Цену уточним",z7="textbutton",z8="fotomag.smart.opened.43",z9="</textarea></label>",za="mugs",zb="primary",zc="direct",zd="disabled",ze="selected",zf="</small><strong>",zg="По согласованию",zh="copies",zi="Сублимационная",zj="#pro-mug-zoom",zk="</button>",zl="</p>",zm="Без артикула",zo="pages",zp="file-",zu="Струйная";
const $=s=>document.querySelector(s);
const M=window.FMPro,main=$('#pro-main'),foot=$('#pro-footer');
if(!FMTransfer.sourceAllowed()){main.textContent='Откройте Smart Order по официальному адресу FotoMag.';return;}
const esc=x=>String(x??'').replace(/[&<>"']/g,v=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[v]));
const money=n=>n.toLocaleString('ru-RU')+' ₽';
const price=q=>q.unknown?(q.known?money(q.known)+' + уточнение':z6):money(q.known);
const services={photos:['Фотографии','На фотобумаге · 10×15 от 35 ₽','photo'],documents:['Обычная бумага','А4 / А3 · цветная и чёрно-белая','doc'],id:['Фото на документы','450 ₽ за комплект','id'],mugs:['Кружки с фото','139 моделей','gift'],gifts:['Фотосувениры','28 направлений','gift'],restore:['Реставрация',zg,'restore'],scan:['Оцифровка',zg,'scan'],other:['Индивидуальный заказ',zg,'other']};
let cart=[],service=z2,cfg=M.def(),files=[],copies=[],edit=null,expected=0,hadNotes=false,step=0,seq=0,busy=false,message='',draftBroken=false,channel=zc,query='',series='',active=false,q3=[],q2=false;
let q0=12,pendingEntry=null,qt=null,easy=false,extra=false;
let q1=0,qc={},q5={},contextId=null,qx=0;
const contexts=new Map(),views=new Map(),pageKey=crypto.randomUUID();
const qn=M.key+'.mug';
const qg='Настройки восстановлены. Файлы и пожелания укажите заново.';
let qa=false,q8=0,viewSeq=0,qu=false;
const qe=new Map(),live=document.createElement('p');
live.className='sr-only';live.setAttribute('role','status');live.setAttribute('aria-live','polite');main.before(live);
const b=(action,text,classes='',attrs='')=>'<button type="button" class="'+classes+'" data-action="'+action+'" '+attrs+'>'+text+zk;
const heading=(title,desc='')=>easy?b('back',z1z,'back')+'<h1 id="pro-heading" tabindex="-1">'+esc(title)+zs+esc(desc)+zl:'<div class="topline">'+b('back',z1z,'back',step===0?zd:'')+'<span>Шаг '+Math.min(step+1,6)+' из 6</span></div><div class="progressbar" aria-hidden="true">'+Array.from({length:6},(_,i)=>'<i class="'+(i<=step?'on':'')+'"></i>').join('')+'</div><h1 id="pro-heading" tabindex="-1">'+esc(title)+zs+esc(desc)+zl;
const opt=(v,l,current)=>'<option value="'+esc(v)+'" '+(current===v?ze:'')+'>'+esc(l)+'</option>';
const select=(key,label,options)=>'<label>'+esc(label)+'<select data-config="'+key+'">'+options.map(v=>Array.isArray(v)?opt(v[0],v[1],cfg[key]):opt(v,v,cfg[key])).join('')+'</select></label>';
const qy=(key,value)=>Object.hasOwn(qc,key)?qc[key]:value;
const qz=key=>' aria-invalid="'+!!q5[key]+'" aria-describedby="pro-error-'+key+(key===zo?' pro-pages-help':'')+'"';
const q10=key=>'<span class="field-error" id="pro-error-'+key+'" '+(q5[key]?'':'hidden')+'>'+esc(q5[key]||'')+z13;
const quantity=(attrs,key,label,value,min=1,max=999)=>'<div class="qty">'+b('qty','−','','data-value="-1" aria-label="Уменьшить: '+esc(label)+'"')+'<label>'+esc(label)+'<input type="number" min="'+min+'" max="'+max+'" step="1" '+attrs+' value="'+esc(qy(key,value))+'"'+qz(key)+'>'+q10(key)+'</label>'+b('qty','+','','data-value="1" aria-label="Увеличить: '+esc(label)+'"')+z3;
const num=(key,label,min=1,max=999)=>quantity('data-config="'+key+'"',key,label,cfg[key],min,max);
const choice=(key,values)=>'<div class="choicegrid">'+values.map(v=>{let [k,t,s]=Array.isArray(v)?v:[v,v,''];return zq+(cfg[key]===k?ze:'')+'" data-set="'+key+'" data-value="'+esc(k)+z5+(cfg[key]===k)+'">'+esc(t)+(s?'<small>'+esc(s)+'</small>':'')+zk}).join('')+z3;
function go(n){
q13();saveContext();step=n;message='';
if(qa)pushView(n);
render({heading:true});window.scrollTo(0,0);
}
function warn(t){message=t;render()}
function saveContext(){
if(!active)return;
if(contextId===null)contextId=++qx;
const previous=contexts.get(contextId);
contexts.set(contextId,{rowId:edit??previous?.rowId??null,snapshot:{service,cfg:{...cfg},files:[...files],copies:[...copies],edit,expected,hadNotes,query,series,catalogShown:q0,restoredCopies:[...q3],copiesNeedReview:q2,previewIndex:q1,rawInputs:{...qc},inputErrors:{...q5}}});
}
function q13(){
if(!qa)return;
const view=views.get(q8);if(view){view.focus=qh();view.scroll=[scrollX,scrollY]}
}
function pushView(n,modal=false){
for(const index of views.keys())if(index>q8)views.delete(index);
const reachable=new Set([...views.values()].map(v=>v.context));if(active)reachable.add(contextId);
const discarded=[];for(const [id,c] of contexts)if(!reachable.has(id)){discarded.push(...(c.snapshot?.files||[]));contexts.delete(id)}
const retained=new Set([...files,...cart.flatMap(r=>r.files),...[...contexts.values()].flatMap(c=>c.snapshot?.files||[])]);
for(const file of new Set(discarded))if(!retained.has(file))M.release(file);
const parent=q8;q8=++viewSeq;
views.set(q8,{easy,step:n,context:active?contextId:null,modal,parent,focus:null,scroll:[0,0]});
history.pushState({fmSmart432:pageKey,view:q8,step:n},'');
}
function loadContext(id){
const saved=contexts.get(id);if(!saved)return false;
if(saved.rowId!==null&&!cart.some(r=>r.id===saved.rowId))return false;
if(!saved.snapshot){
const r=cart.find(r=>r.id===saved.rowId);if(!r)return false;
saved.snapshot={service:r.service,cfg:{...r.cfg},files:[...r.files],copies:r.files.length&&r.cfg.individual?[...r.fileCopies]:r.files.map(()=>r.cfg.copies),edit:r.id,expected:r.files.length?0:r.fileCount,hadNotes:r.hadNotes,query:'',series:'',catalogShown:12,restoredCopies:r.files.length?[]:[...r.fileCopies],copiesNeedReview:!r.files.length&&r.cfg.individual&&r.fileCount>0,previewIndex:0,rawInputs:{},inputErrors:{}};
}
const s=saved.snapshot;
({service,edit,expected,hadNotes,query,series,catalogShown:q0,copiesNeedReview:q2,previewIndex:q1}=s);
cfg={...s.cfg};files=[...s.files];copies=[...s.copies];q3=[...s.restoredCopies];qc={...s.rawInputs};q5={...s.inputErrors};contextId=id;active=true;return true;
}
function closeZoom(){
if(qa&&views.get(q8)?.modal){history.back();return}
$(zj)?.close();
}
function initHistory(){
saveContext();qa=true;
views.set(0,{easy,step,context:active?contextId:null,modal:false,parent:null,focus:null,scroll:[scrollX,scrollY]});
history.replaceState({fmSmart432:pageKey,view:0,step},'');
history.scrollRestoration='manual';
window.addEventListener('popstate',ev=>{
if(ev.state?.fmSmart432!==pageKey||!views.has(ev.state.view)){
if(ev.state?.fmSmart432&&Number.isInteger(ev.state.step)&&ev.state.step>=0&&ev.state.step<=5){
step=ev.state.step;if([1,2].includes(step)&&!active)step=cart.length?3:0;
message=qg;render({heading:true});
}
return;
}
q13();saveContext();$(zj)?.close();
q8=ev.state.view;const view=views.get(q8);step=view.step;message='';
if(view.context!==null&&!loadContext(view.context)&&[1,2].includes(step)){
step=cart.length?3:0;message='Эта позиция была удалена или её изменения отменены. Сохранённая корзина доступна.';
}
easy=!!view.easy&&!cart.length&&!files.length&&!expected&&!cfg.individual&&!hadNotes&&!cfg.notes;
render({focus:view.focus,heading:!view.focus});
if(view.modal&&step===2)zoomMug(true);
requestAnimationFrame(()=>window.scrollTo(...view.scroll));
});
}
function leaveWarning(ev){ev.preventDefault();ev.returnValue=''}
function qf(){
const needs=files.length>0||!!cfg.notes||cart.some(r=>r.files.length||r.cfg.notes)||[...contexts.values()].some(c=>c.snapshot&&(c.snapshot.files.length||c.snapshot.cfg.notes));
if(needs!==qu){window[needs?'addEventListener':'removeEventListener']('beforeunload',leaveWarning);qu=needs}
}
function errorKey(t){return t.dataset.fileCopies===undefined?t.dataset.config:zp+t.dataset.fileCopies}
function qv(key){
if(key.startsWith(zp))return service===z2&&cfg.individual&&Number(key.slice(5))<files.length;
return key===zh?!(service===z2&&cfg.individual):service===z4;
}
function qm(){return Object.keys(q5).some(qv)}
function qd(t){
const key=errorKey(t);if(!key)return;
qc[key]=t.value;let error='';
if(t.type==='number'){
const n=t.valueAsNumber,min=Number(t.min),max=Number(t.max);
if(!t.value||!Number.isInteger(n)||n<min||n>max)error='Введите целое число от '+min+' до '+max+'.';
else if(t.dataset.fileCopies!==undefined)copies[Number(t.dataset.fileCopies)]=n;else cfg[key]=n;
}else if(key===zo){
try{cfg.pages=M.config({...cfg,pages:t.value}).pages}catch(_){error='Страницы: например, 1,3–5. Проверьте диапазон.'}
}
if(error)q5[key]=error;else delete q5[key];
t.setAttribute('aria-invalid',String(!!error));
const hint=document.getElementById('pro-error-'+key);if(hint){hint.textContent=error;hint.hidden=!error}
refreshQuote();
}
function q4(){
main.querySelectorAll(z0).forEach(qd);
if(!qm())return true;
if(step!==2)go(2);
const first=main.querySelector('[aria-invalid="true"]');
if(first){first.focus({preventScroll:true});first.scrollIntoView({block:'center'})}
live.textContent='Исправьте отмеченное поле. Позиция не сохранена.';
return false;
}
function qh(){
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
if(!target&&!toHeading&&saved?.action===zy)target=main.querySelector('[data-action="removeFile"][data-index="'+Math.max(0,Number(saved.index)-1)+'"]')||main.querySelector('#pro-files');
if(!target&&!toHeading&&saved?.action==='delete')target=main.querySelector('[data-action="delete"]')||main.querySelector('[data-action="new"]');
if(!target&&(toHeading||saved))target=main.querySelector('#pro-heading');
if(target){target.focus({preventScroll:true});if(saved?.range&&!toHeading&&target.matches(saved.selector)){try{target.setSelectionRange(...saved.range)}catch(_){}}}
}
function q6(kind,c){
if(kind==='id'){const f=M.idFormats[c.idFormat];return f[0]+' · '+f[1]+' шт. в комплекте · '+c.copies+' компл. · '+money(M.prices.id450)+' за комплект'}
if(kind===z2)return [c.format.replace('x','×')+' см',c.paper,c.method,c.framing,c.individual?'Количество для каждого фото':c.copies+' экз. каждого фото'].join(' · ');
if(kind===z4)return [c.docFormat,c.color,c.sides,c.scale,c.copies+' экз.',c.pages?'Страницы '+c.pages:'Все страницы'].join(' · ');
if(kind===za){const m=M.item(c.sku);return m?m.name+' · '+(m.price===null?z6:money(m.price)):'Модель выберете на следующем шаге'}
return M.labels[kind];
}
function entryPanel(){
if(!pendingEntry)return '';
const c={...M.def(),...pendingEntry.cfg};
return '<section class="panel entry-conflict" id="pro-entry-conflict" aria-labelledby="entry-title"><h2 id="entry-title">Сохранить текущий заказ?</h2><p>Вы открыли: <b>'+esc(M.labels[pendingEntry.service])+'</b>. '+esc(q6(pendingEntry.service,c))+'.</p><p>Текущая корзина и настройки сохранены.</p>'+b('entryContinue','Продолжить текущий заказ',zb)+(draftBroken?'<p class="fine">Сначала решите, сохранить ли прежний черновик.</p>':active?b('entrySaveAdd','Сохранить текущую позицию и добавить услугу',z1)+b(zz,'Отказаться от несохранённых изменений и добавить',z7):b('entryAdd','Добавить выбранную услугу',z1))+'</section>';
}
function ql(entry){
let next;try{next=M.config({...M.def(),...entry.cfg})}catch(e){warn(e.message);return false}
q9();active=true;service=entry.service;cfg=next;pendingEntry=null;go(1);return true;
}
function qs(){
let entry;try{entry=window.FMEntry?.consume()}catch(_){entry={error:'Не удалось проверить параметры перехода.'}}
if(!entry)return false;
if(entry.error){warn(entry.error);return true}
if(cart.length||active||draftBroken||busy){pendingEntry=entry;render();return true}
try{ql(entry)}catch(e){warn(e.message)}return true;
}
function qb(){return !active||window.confirm('Отменить несохранённые изменения? Корзина сохранится.')}
function row(){return {id:edit??seq+1,service,cfg:{...cfg},files:[...files],fileCount:files.length||expected,fileCopies:cfg.individual?[...copies]:[],hadNotes:hadNotes&&!cfg.notes}}
function remember(){
if(draftBroken)return;
try{
const saved=M.draft(cart);if(easy)saved.easy=true;let pending=null;
if(active){
const r=row();r.fileCount=expected||files.length;
if(r.cfg.individual)r.fileCopies=Array.from({length:r.fileCount},(_,i)=>copies[i]??q3[i]??r.cfg.copies);
const current={active:M.draft([r],true).rows[0],edit};
if(service===za&&!cfg.sku){pending=current;saved.mugPending=true}else Object.assign(saved,current);
}
const raw=JSON.stringify(saved);
if(pending)sessionStorage.setItem(qn,JSON.stringify({...pending,base:raw}));
sessionStorage.setItem(M.key,raw);if(!pending)sessionStorage.removeItem(qn);
}catch(_){message='Черновик не сохранился. Не закрывайте страницу.'}
}
function q9(keepHistory=false){
if(contextId!==null&&!keepHistory){const c=contexts.get(contextId);if(c?.rowId!==null&&c?.rowId!==undefined)c.snapshot=null;else contexts.delete(contextId)}
for(const f of files)if(!cart.some(r=>r.files.includes(f)))M.release(f);
files=[];copies=[];expected=0;edit=null;hadNotes=false;cfg=M.def();query='';series='';q0=12;active=false;q3=[];q2=false;q1=0;qc={};q5={};contextId=null;
}
function totalBytes(current=files,rowId=edit){return [...new Set([...current,...cart.filter(r=>r.id!==rowId).flatMap(r=>r.files)])].reduce((n,f)=>n+f.size,0)}
function hero(key,title,amount,sub){
return '<div class="hero"><div><small>'+esc(title)+zf+esc(amount)+'</strong><span>'+esc(sub)+'</span></div><div class="art '+key+'" aria-hidden="true"></div></div>';
}
function chooseScreen(){
return heading('Что будем печатать?','Выберите бумагу или другую услугу.')+
'<div class="servicegrid">'+Object.entries(services).map(([k,a])=>'<button class="servicecard" type="button" data-service="'+k+'"><img class="serviceillustration" src="service-'+k+'.webp" width="480" height="320" loading="lazy" decoding="async" alt="" aria-hidden="true"><b>'+esc(a[0])+zv+esc(a[1])+'</small></button>').join('')+'</div><p class="fine">Модель изделия — в каталоге.</p>'+
'<div class="panel"><b>Ваш заказ</b><p>Позиций в корзине: '+cart.length+zl+b('cart','Открыть корзину',zb)+z3;
}
function duplicate(f){return !!f.hash&&files.filter(x=>x.hash===f.hash).length>1}
function fileList(){
return files.map((f,i)=>{
const q=M.quality(f,service,cfg);
return '<div class="filecard"><div class="thumb">'+(f.url?'<img src="'+esc(f.url)+'" alt="Предпросмотр файла">':'<b>'+esc(f.ext.toUpperCase())+'</b>')+'</div><div class="fileinfo"><b>'+esc(f.file.name)+zv+Math.ceil(f.size/1024)+' КиБ</small><span class="'+q.severity+'">'+esc(q.text)+z13+(duplicate(f)?'<span class="warn">Совпадают байты</span>':'')+(service===z2&&!cfg.individual?'<span data-count>Экземпляров: '+cfg.copies+z13:'')+(service===z2&&cfg.individual?quantity('data-file-copies="'+i+'"',zp+i,z16+f.file.name,copies[i]):'')+z3+b(zy,'×','remove','data-index="'+i+'" aria-label="Убрать файл: '+esc(f.file.name)+'"')+z3;
}).join('');
}
function fileScreen(){
return heading(service===za?'Выберите кружку и фото':'Добавьте файлы',service===za?'Фото можно добавить позже. Сначала можно выбрать модель.':M.labels[service])+
(service==='id'?'<details class="notice"><summary>Фото дома · до и после</summary><img width="100%" src="../id-pair.webp" alt="Дома и после обработки"><br>Пример создан нейросетью. Смотрите прямо, снимайте у окна без фильтров. Фон заменим.</details>':'')+
'<div class="selection-summary"><b>'+esc(q6(service,cfg))+'</b>'+b('editParams',service===za?z14:'Изменить параметры',z7)+'</div><p class="notice" id="pro-file-handoff">В AGFA выберите файлы заново, в чате прикрепите их к заданию.</p>'+
(expected&&files.length!==expected?'<p class="notice">Было '+expected+' файл(ов). Файлы не сохранены. Выберите заново.</p>'+b('acceptCount','Подтвердить число файлов',z1):'')+
(hadNotes&&!cfg.notes?'<p class="notice">Пожелания не сохранены. Введите заново.</p>':'')+
'<label class="picker">↑<b>'+(files.length?'Добавить ещё файлы':'Выбрать файлы')+'</b><small id="pro-file-limits">До 10 · 25 МиБ каждый · 100 МиБ всего. JPG, PNG, WebP, HEIC/HEIF, PDF, DOCX, XLSX.</small><input type="file" id="pro-files" multiple aria-describedby="pro-file-limits pro-file-handoff pro-file-state" accept=".jpg,.jpeg,.png,.webp,.heic,.heif,.pdf,.docx,.xlsx"></label><p class="file-state" id="pro-file-state">Сейчас в позиции: '+files.length+' файл(ов). '+(files.length?'Они показаны ниже. Выбор выше добавляет новые файлы.':'')+zl+
zr+fileList()+'</div><p class="fine">Проверка на вашем устройстве. Дубликаты сохраняются.</p>';
}
function q14(){
const rows=M.catalog().filter(x=>(!series||x.series===series)&&M.matchesProduct(x,query));
const qi=M.item(cfg.sku),img=x=>x.image?'<img loading="lazy" decoding="async" src="../../'+esc(x.image)+'" alt="'+esc(x.name)+'">':'<span class="noimage">Фотография модели пока недоступна</span>';
return (qi?'<section class="panel mugchosen selected" aria-label="Выбранная кружка">'+(qi.image?b('zoomMug',img(qi),'mug-photo','aria-label="Увеличить фотографию выбранной кружки"'):img(qi))+'<div><small>Ваш выбор</small><h2>'+esc(qi.name)+'</h2><p>Серия: '+esc(qi.series)+'<br>'+esc(M.productColor(qi))+' · '+esc(qi.sku?z1x+qi.sku:zm)+'</p><strong>'+esc(qi.price===null?z6:money(qi.price))+'</strong><a class="textbutton" href="'+esc(M.productURL(qi))+'" target="_blank" rel="noopener noreferrer">Страница модели</a></div></section>':'<div class="panel"><h2>Выберите свою кружку</h2><p>Модель и цена появятся после вашего выбора.</p></div>')+
'<label>Поиск модели<input id="mug-search" type="search" value="'+esc(query)+'" maxlength="80" placeholder="Название, цвет, артикул"></label>'+
'<label>Серия<select id="mug-series">'+opt('','Все серии (31)',series)+[...new Set(M.catalog().map(x=>x.series))].map(x=>opt(x,x,series)).join('')+'</select></label><p class="catalog-count" id="mug-count" role="status">Показано '+Math.min(q0,rows.length)+' из '+rows.length+' моделей</p>'+
(query||series?b(z10,'Сбросить поиск и серию',z7):'')+
'<div class="servicegrid" id="mug-products">'+rows.slice(0,q0).map(x=>'<button type="button" class="servicecard product '+(cfg.sku===M.skuKey(x)?ze:'')+'" data-set="sku" data-value="'+esc(M.skuKey(x))+z5+(cfg.sku===M.skuKey(x))+'">'+img(x)+'<b>'+esc(x.name)+zv+esc(M.productColor(x))+' · '+esc(x.sku?z1x+x.sku:zm)+zf+esc(x.price===null?z6:money(x.price))+'</strong></button>').join('')+z3+
(rows.length>q0?b('showMoreMugs','Показать ещё '+Math.min(12,rows.length-q0),z1):rows.length?'':'<p class="notice">Таких моделей не найдено. Попробуйте другое название, цвет или артикул.</p>');
}
function zoomMug(fromHistory=false){
const m=M.item(cfg.sku);if(!m?.image)return;
if($(zj))return;
if(qa&&!fromHistory){q13();saveContext();pushView(step,true)}
const opener=document.activeElement,dialog=document.createElement('dialog');dialog.id='pro-mug-zoom';dialog.className='product-zoom';dialog.setAttribute('aria-labelledby','pro-zoom-title');
dialog.innerHTML=b('closeZoom','Закрыть',z1,'autofocus')+'<h2 id="pro-zoom-title">'+esc(m.name)+'</h2><p>'+esc(M.productColor(m))+' · '+esc(m.sku?z1x+m.sku:zm)+'</p><img src="../../'+esc(m.image)+'" alt="'+esc(m.name)+'"><strong>'+esc(m.price===null?z6:money(m.price))+'</strong>';
dialog.addEventListener('cancel',ev=>{ev.preventDefault();closeZoom()});
dialog.addEventListener('close',()=>{dialog.remove();if(opener?.isConnected)opener.focus({preventScroll:true})},{once:true});
main.append(dialog);dialog.showModal();
}
function easyPrice(){return service===z2&&cfg.format==='10x15'?money(cfg.method===zu?M.prices.inkjet10x15:M.prices.dye10x15)+'/шт.':z6}
function easyText(){return 'FotoMag · '+M.labels[service]+'\n'+q6(service,cfg)+(service===z4&&cfg.lam?z17+cfg.lam:'')+'\n'+easyPrice()+'\nФайлы приложу. Итог подтвердит сотрудник.'}
function delivery(){return easy?FMTransfer.planOptions(row()):M.transferable(cart)}
function qo(){
if(qm())return '<p class="notice">Исправьте отмеченные поля, чтобы рассчитать стоимость и сохранить позицию.</p>';
if(easy)return '<div class="quote"><strong>'+easyPrice()+'</strong>Итог подтвердит сотрудник</div>';
try{const q=M.quote(row());return zn+esc(price(q))+zw+esc(q.detail)+'</small></div>'}
catch(_){return '<p class="notice" id="pro-selection-help">'+(service===za&&!cfg.sku?'Выберите модель кружки, чтобы добавить её в корзину.':'Проверьте параметры заказа.')+zl}
}
function refreshQuote(){
remember();for(const n of main.querySelectorAll('[data-count]'))n.textContent=z16+cfg.copies;const slot=main.querySelector('#pro-quote-slot');if(slot)slot.innerHTML=qo();live.textContent=message;
}
function params(){
let h=easy?'<h1 id="pro-heading" tabindex="-1">Быстрый заказ</h1><div class="choicegrid">'+[z2,z4].map(k=>'<button class="chip '+(service===k?ze:'')+'" data-service="'+k+z5+(service===k)+'">'+services[k][0]+zk).join('')+z3:heading('Настройте заказ',M.labels[service])+b('editFiles','Добавить или заменить файлы',z7);
const more=!easy||extra;
const extras=easy?b('extra',extra?'Скрыть настройки':'Дополнительные настройки',z7,'aria-expanded="'+extra+'"'):'';
if(service===z2){
h+=(easy?'':hero('photo','Выбранный формат',cfg.format.replace('x','×')+' см',cfg.paper+' · '+cfg.method))+'<h2>Размер фото</h2>'+choice('format',[['10x15','10×15','см'],['15x21','15×21','см'],['21x30','21×30','см']])+'<h2>Фотобумага</h2>'+choice('paper',[[z1p,z1p,'Блеск, яркие цвета'],[z24,z24,'Меньше бликов']])+'<h2>Способ печати</h2>'+choice('method',[[zu,zu,'10×15 — 35 ₽/шт.'],[zi,zi,'10×15 — 55 ₽/шт.']])+'<details class="fm-ph"><summary>ⓘ Чем отличаются технологии?</summary><p>Струйная: капли чернил, детализация, выбор фотобумаги.</p><p>Сублимация: термоперенос, плавные оттенки, защитный слой.</p></details>'+(cfg.method===zi&&cfg.format!=='10x15'?'<p class="notice" role="status">Размер и цену сублимации уточнит сотрудник.</p>':'')+(cfg.individual?'':num(zh,'Экземпляров каждого фото'))+extras+(more?'<h2>Размещение</h2>'+choice('framing',[[zx,'Целиком','с полями'],['По формату с обрезкой','По формату','с обрезкой']]):'')+(easy?'':'<label class="check"><input type="checkbox" data-config="individual" '+(cfg.individual?'checked':'')+'>Индивидуальное количество каждого фото</label>');
}else if(service==='id'){
h+=hero('id','Стоимость комплекта','450 ₽','Из вашего снимка, без новой съёмки')+'<h2>Комплект</h2>'+choice('idFormat',Object.entries(M.idFormats).map(([k,v])=>[k,v[0],v[1]+' шт.']))+num(zh,'Комплектов')+'<p class="notice">Прямой взгляд, ровные плечи, мягкий свет, без фильтров. Для паспорта РФ — без изменения внешности. Новая съёмка в FotoMag отдельно: 750 / 850 ₽.</p>';
}else if(service===z4){
h+='<h2>Формат обычной бумаги</h2>'+choice('docFormat',[['A4','А4','210 × 297 мм'],['A3','А3','297 × 420 мм']])+'<h2>Цветность</h2>'+choice('color',M.enums.color) +num(zh,'Экземпляров каждого документа')+extras+(more?'<h2>Стороны печати</h2>'+choice('sides',M.enums.sides)+'<h2>Масштаб</h2>'+choice('scale',M.enums.scale)+'<label>Страницы<input data-config="pages" value="'+esc(qy(zo,cfg.pages))+'" maxlength="80" placeholder="Например, 1,3–5"'+qz(zo)+'>'+q10(zo)+'<small id="pro-pages-help">Пусто — все страницы. Листы считаем отдельно для каждой копии.</small></label>'+num('lam','Ламинация '+cfg.docFormat+' (листов)',0)+'<small>'+(cfg.docFormat==='A4'?money(M.prices.lamA4)+' за лист':'A3 — цену уточним')+'</small>':'');
}else if(service===za){h+=q14()+num(zh,'Количество кружек')+(files.some(f=>f.url)?'<div class="panel"><b>Фото для нанесения</b><div class="mugmock"><img src="'+esc(files.find(f=>f.url).url)+'" alt="Демонстрация фотографии"></div><small>Схема, не производственный макет.</small></div>':'')}
else if(service==='gifts'){h+=select('gift','Изделие',[['','Выберите изделие'],...M.gifts()])+num(zh,z1i)}
else h+=num(zh,z1i);
if(easy)return h+'<p class="fine">Файлы — на следующем этапе.</p><div id="pro-quote-slot">'+qo()+z3+b('easyPro','Расширенный заказ',z7)+b('easyAll','Все услуги',z7);
if((service===z2||service==='id')&&files.some(f=>f.url)){
if(!files[q1]?.url)q1=files.findIndex(f=>f.url);
h+='<section class="panel" aria-labelledby="preview-title"><h2 id="preview-title">Предпросмотр печати</h2><p id="preview-file-label">Файл '+(q1+1)+' из '+files.length+': '+esc(files[q1].file.name)+'</p><div class="preview-picker" role="group" aria-label="Выбор исходника для предпросмотра">'+files.map((f,i)=>f.url?b('previewFile',String(i+1),'chip '+(i===q1?ze:''),'data-index="'+i+z5+(i===q1)+'" aria-label="Показать файл '+(i+1)+': '+esc(f.file.name)+'"'):'').join('')+'</div><canvas id="crop-preview" width="300" height="300" aria-label="Предварительный вид отпечатка" aria-describedby="preview-file-label preview-help"></canvas><p class="fine" id="preview-help">'+(service===z2?'Общее размещение для всех снимков: '+esc(cfg.framing)+'. ':'')+'Поля или обрезка — схема. Оригиналы и тираж не меняются.</p></section>';
}
if(service===z2&&cfg.individual&&q2){h+='<p class="notice">Количество восстановлено по прежнему порядку. Сверьте его с заново выбранными фотографиями.</p>'+b('confirmCopies','Подтверждаю соответствие количества снимкам',z1)}
h+=zr+fileList()+'</div><label>Пожелания (по желанию)<textarea data-config="notes" maxlength="500" rows="3" placeholder="Комментарий сотруднику">'+esc(cfg.notes)+z9;
h+='<div id="pro-quote-slot">'+qo()+z3;
return h;
}
function cardLine(r,i,editable){
const q=M.quote(r),m=r.service===za?M.item(r.cfg.sku):null;
const label='позицию '+(i+1)+': '+(m?m.name:M.labels[r.service]);
return '<article class="cartline">'+(m?(m.image?'<img src="../../'+esc(m.image)+'" alt="">':'<div class="noimage mini">Нет фото</div>'):'<span class="cartmark">'+(i+1)+z13)+'<div><h3>'+esc(M.labels[r.service])+'</h3><p>'+esc(q.detail)+zl+(m?'<small>Серия: '+esc(m.series)+'</small><a class="textbutton" href="'+esc(M.productURL(m))+'" target="_blank" rel="noopener noreferrer">Страница модели</a>':'')+'<small>Файлов: '+r.fileCount+(r.files.length!==r.fileCount?' · выбрать заново':'')+(r.hadNotes&&!r.cfg.notes?' · восстановить пожелания':'')+zf+esc(price(q))+'</strong>'+(editable?'<div class="actions">'+b('edit','Изменить',z1,'data-id="'+r.id+'" aria-label="Изменить '+esc(label)+'"')+b('delete','Удалить',z1,'data-id="'+r.id+'" aria-label="Удалить '+esc(label)+'"')+z3:'')+'</div></article>';
}
function cartScreen(){
const t=M.totals(cart);
return heading('Ваша корзина','Состав заказа.')+'<div class="quote">Предварительная сумма<strong>'+esc(price(t))+zw+cart.length+' позиций · итог подтвердит сотрудник</small></div>'+
cart.map((r,i)=>cardLine(r,i,true)).join('')+(!cart.length?'<p>Пока нет позиций.</p>':'')+b('new','+ Добавить услугу',z1)+'<p class="fine">Смешанный заказ — одно задание сотруднику.</p>';
}
function review(){
const t=M.totals(cart),p=M.transferable(cart);
return heading('Проверьте заказ','Услуги, параметры, файлы и стоимость перед передачей.')+cart.map((r,i)=>cardLine(r,i,false)).join('')+zn+esc(price(t))+'</strong></div><div class="panel"><h2>Как передать заказ</h2><p>'+esc(p.mode===zc?'После перехода выберите файлы заново.':p.reason)+'</p><p class="fine">Ничего не отправлено. Нужно подтверждение приёма.</p></div><label>Техническое задание для сотрудника<textarea id="pro-order-text" readonly rows="8">'+esc(M.orderText(cart))+z9+b('copy','Скопировать задание',z1);
}
function channelLinks(channel){
const links=channel===z19?[["MAX", "https://max.ru/u/f9LHodD0cOJ4xQH5eXwmG7FE-sm42CyZd4DzqF_2BbIDG9GFNtKI4fbc5LU"], ["Telegram", "https://t.me/Gug18aa"], [z1r, "https://vk.com/write103477713"], ["E-mail", "mailto:kodakprint@yandex.ru"], ["SMS", "sms:+79124665090"]]:[["MAX", "https://max.ru/id180904019369_bot"], ["Telegram", "https://t.me/fotomag_orders_bot"], [z1r, "https://vk.com/write-20848548"]];
return '<div class="channel-links">'+links.map(([label,href])=>'<a class="channel-link" href="'+esc(href)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>').join('')+z3;
}
function qp(){try{return sessionStorage.getItem(z8)!==null}catch(_){return true}}
function send(){
const p=delivery(),opened=qp();
const routes=p.mode===zc?[zc,z19,'bot']:[z19,'bot'];
if(!routes.includes(channel))channel=routes[0];
const text='<label>Готовое описание<textarea id="pro-order-text" readonly rows="'+(easy?4:9)+'">'+esc(easy?easyText():M.orderText(cart))+z9+b('copy','1. Скопировать задание',z1);
return heading('Выберите способ','Выберите канал. Оплата после согласования.')+(easy?'<p>'+esc(q6(service,cfg))+(service===z4&&cfg.lam?z17+cfg.lam:'')+zl:'')+
(p.mode===zc?'':zt+esc(p.reason)+' Ничего ещё не отправлено.</p>')+
'<div class="routegrid">'+routes.map(k=>zq+(channel===k?ze:'')+'" data-route="'+k+z5+(channel===k)+'">'+({direct:easy?'В магазине':'Файлы в AGFA',human:'Сотрудник',bot:'Бот'}[k])+zk).join('')+z3+
(channel===zc?'<div class="panel"><h2>Через форму FotoMag</h2><p>'+(easy?'Wi-Fi AGFA. Подтвердите и выберите файлы.':'AGFA переносит параметры. Вложения выберите заново и проверьте количество.')+zl+b('transfer',easy?'Выбрать файлы в AGFA':'Открыть форму в AGFA',zb,!opened?'':zd)+(opened?'<p class="notice">Форма уже открывалась. Проверьте предыдущую вкладку и квитанцию.</p>'+b('reopen','Предыдущая заявка проверена — разрешить переход',z1):'')+z3+(easy?'':text):'<div class="panel"><h2>'+ (channel===z19?'Передать сотруднику':'Бот FotoMag')+'</h2><p>Скопируйте задание и прикрепите файлы в чате.</p>'+text+'<h3>2. Откройте канал и отправьте задание</h3>'+channelLinks(channel)+'<p class="fine">Заявка не принята до ответа сотрудника или бота.</p></div>');
}
function drawPreview(){
const c=$('#crop-preview'),f=files[q1];
if(!c||!f)return;const q=M.quality(f,service,cfg),mm=q.mm;if(!mm)return;
const scale=Math.min(300/mm[0],300/mm[1]);c.width=Math.round(mm[0]*scale);c.height=Math.round(mm[1]*scale);
const ctx=c.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);
const im=new Image();im.onload=()=>{if(!c.isConnected)return;const ratio=(q.fit?Math.min:Math.max)(c.width/im.naturalWidth,c.height/im.naturalHeight);ctx.drawImage(im,(c.width-im.naturalWidth*ratio)/2,(c.height-im.naturalHeight*ratio)/2,im.naturalWidth*ratio,im.naturalHeight*ratio)};im.src=f.url;
}
function render(options={}){
const saved=options.focus||qh();
main.classList.toggle('fm-pp',step===2&&[z2,z4].includes(service));main.classList.toggle('fm-easy',easy);
main.innerHTML=[chooseScreen,fileScreen,params,cartScreen,review,send][step]();
if(message)main.insertAdjacentHTML(z11,zt+esc(message)+zl);
if(pendingEntry)main.insertAdjacentHTML(z11,entryPanel());
if(draftBroken)main.insertAdjacentHTML(z11,'<div class="notice">Сохранённый черновик не удалось проверить. Он не перезаписан. '+b('clearBroken','Начать новый черновик',z1)+z3);
const needsMug=service===za&&!M.item(cfg.sku);
foot.hidden=false;foot.innerHTML=step===0?b('cart','Корзина · '+cart.length,zb):step===1?b('params',service===za?z14:'Далее · параметры',zb,busy?zd:''):step===2?b(easy?'send':'saveRow',easy?'Далее — отправить файлы':edit!==null?'Сохранить изменения':'Добавить в корзину',zb,(busy||needsMug?zd:'')+(needsMug?' aria-describedby="pro-selection-help"':'')):step===3?b('review','Проверить заказ',zb,cart.length?'':zd):step===4?b('send','Выбрать способ передачи',zb,cart.length?'':zd):'<p>FotoMag · Ваш лучший кадр</p>';
if(step===2)drawPreview();
if(!busy){remember();saveContext();qf()}
main.setAttribute('aria-busy',String(busy));
if(busy)main.querySelectorAll('button,input,select,textarea').forEach(x=>x.disabled=true);
live.textContent=message||(pendingEntry?'Новая услуга ожидает вашего выбора. Текущая работа сохранена.':'');
restoreFocus(saved,options.heading===true);
}
async function addFiles(list){
if(busy)return;saveContext();const target=contextId,q7=[...files],qk=[...copies],qq=cfg.copies,qw=[...q3],reviewCopies=q2;
qt=qh();busy=true;message='Проверяем файлы на устройстве…';render();
const rejected=[];let added=0;
try{
for(const f of list){
if(q7.length>=10||totalBytes(q7,contexts.get(target)?.rowId??null)+f.size>100*1024*1024){rejected.push(f.name+': превышен лимит');continue}
try{
const a=await M.analyze(f),saved=contexts.get(target)?.snapshot;
if(!saved){M.release(a);break}
q7.push(a);qk.push(reviewCopies?(qw[q7.length-1]??qq):qq);saved.files=[...q7];saved.copies=[...qk];
if(contextId===target){files=[...q7];copies=[...qk]}added++;
}catch(e){rejected.push(f.name+': '+e.message)}
}
}finally{busy=false;const count=q7.length+cart.filter(r=>r.id!==contexts.get(target)?.rowId).reduce((n,r)=>n+r.files.length,0);message='Добавлено файлов: '+added+'. В исходной позиции: '+q7.length+'. Всего выбрано в заказе: '+count+'.'+(rejected.length?' '+rejected.join('; '):'');render({focus:contextId===target?qt:null,heading:contextId!==target});qt=null}
}
function saveRow(openCart=true){
if(!q4())return false;
try{
cfg=M.config(cfg);
if([z2,'id',z4].includes(service)&&!files.length)throw Error('Сначала добавьте исходные файлы.');
if(expected&&files.length!==expected)throw Error('Восстановите прежнее число файлов или подтвердите новое число на экране файлов.');
if(files.some(f=>f.bad))throw Error('Повреждённый файл необходимо заменить.');
if(totalBytes()>100*1024*1024)throw Error('В заказе до 100 МиБ. Удалите лишние файлы.');
if(service===z2&&cfg.individual&&q2)throw Error('Подтвердите соответствие восстановленного количества каждому снимку.');
if(service==='gifts'&&!cfg.gift)throw Error('Выберите изделие.');
if(service===za&&!M.item(cfg.sku))throw Error('Сначала выберите модель кружки.');
if(cart.length>=30&&edit===null)throw Error('В корзине максимум 30 позиций.');
const r=row();M.quote(r);
if(edit!==null){const i=cart.findIndex(x=>x.id===edit);if(i<0)throw Error('Позиция уже удалена из корзины.');const old=cart[i];cart[i]=r;for(const f of old.files)if(!r.files.includes(f))M.release(f)}
else{r.id=++seq;cart.push(r)}
if(service===za)qe.set(r.id,{query,series,catalogShown:q0});
saveContext();if(contextId!==null)contexts.set(contextId,{rowId:r.id,snapshot:null});
for(const c of contexts.values())if(c.rowId===r.id)c.snapshot=null;
files=[];q9(true);remember();if(openCart)go(3);return true;
}catch(e){warn(e.message);return false}
}
function editRow(id){
const r=cart.find(x=>x.id===id);if(!r)return;
if(edit===id){go(files.length||!expected?2:1);return}
if(!qb())return;
q9();contextId=[...contexts].find(([,c])=>c.rowId===r.id)?.[0]??++qx;
contexts.set(contextId,{rowId:r.id,snapshot:null});loadContext(contextId);go(files.length||!expected?2:1);
if(service===za&&qe.has(r.id)){({query,series,catalogShown:q0}=qe.get(r.id));render()}
}
function removeRow(id){
const r=cart.find(x=>x.id===id);if(!r)return;
if(edit===id){if(!qb())return;q9()}
cart=cart.filter(x=>x.id!==id);for(const f of r.files)if(!files.includes(f)&&!cart.some(x=>x.files.includes(f)))M.release(f);
for(const [key,c] of contexts)if(c.rowId===id)contexts.delete(key);
qe.delete(id);
remember();render();
}
document.addEventListener('change',ev=>{
const t=ev.target;
if(t.id==='pro-files'){void addFiles(Array.from(t.files));return}
if(t.id==='mug-series'){series=t.value;q0=12;render();return}
if(t.dataset.fileCopies!==undefined){qd(t);return}
if(t.dataset.config){
const k=t.dataset.config;if(k==='notes'){cfg.notes=t.value.slice(0,500);remember();return}
if(t.type==='number'||k===zo){qd(t);return}
cfg[k]=t.type==='checkbox'?t.checked:t.value;if(k==='individual'&&cfg.individual)copies=files.map((_,i)=>copies[i]||cfg.copies);render();
}
});
function q11(t){query=t.value.slice(0,80);q0=12;render();live.textContent=main.querySelector('#mug-count')?.textContent||''}
document.addEventListener('input',ev=>{
if(ev.target.id==='mug-search'&&!ev.isComposing){q11(ev.target);return}
if(ev.target.matches(z0)){qd(ev.target);return}
if(ev.target.dataset.config==='notes'){cfg.notes=ev.target.value.slice(0,500);remember();qf()}
});
document.addEventListener('keydown',ev=>{
if(ev.key==='Enter'&&!ev.isComposing&&ev.target.matches(z0)){ev.preventDefault();if(step===2&&!easy)saveRow();else q4()}
});
document.addEventListener('compositionend',ev=>{if(ev.target.id==='mug-search')q11(ev.target)});
document.addEventListener('click',async ev=>{
if(ev.target.closest('.channel-link')){live.textContent='Прикрепите файлы и отправьте задание. Заявка не принята.';return}
const t=ev.target.closest('button');if(!t||t.disabled||busy)return;
if(t.dataset.service){if(easy&&step===2){if(!q4())return;service=t.dataset.service;extra=false;render();return}if(service===t.dataset.service){active=true;go(1);return}if(!qb())return;q9();active=true;service=t.dataset.service;go(1);return}
if(t.dataset.set){if(t.dataset.set==='sku'&&!M.item(t.dataset.value))return;cfg[t.dataset.set]=t.dataset.value;render();return}
if(t.dataset.route){channel=t.dataset.route;render();return}
const a=t.dataset.action,id=Number(t.dataset.id);
switch(a){
case 'qty':{const n=t.parentElement.querySelector('input');n.value=Math.max(+n.min,Math.min(+n.max,(Number.isInteger(n.valueAsNumber)?n.valueAsNumber:+n.min)+Number(t.dataset.value)));qd(n);break}
case 'back':{const view=views.get(q8);if(view?.parent!==null&&view?.parent!==undefined)history.back();else if(step===1)go(0);else if(step===2)go(1);else if(step===3)go(0);else if(step===4)go(3);else if(step===5)go(4);break}
case 'new':if(qb()){q9();go(0)}break;
case 'cart':case 'returnCart':go(3);break;
case 'params':case 'editParams':go(2);break;
case 'editFiles':go(1);break;
case 'saveRow':saveRow();break;
case 'entryContinue':pendingEntry=null;render();break;
case 'entryAdd':if(pendingEntry&&!active&&!draftBroken)ql(pendingEntry);break;
case 'entrySaveAdd':if(pendingEntry&&!draftBroken&&saveRow(false))ql(pendingEntry);break;
case zz:if(pendingEntry&&!draftBroken&&qb())ql(pendingEntry);break;
case 'showMoreMugs':{const before=q0;q0+=12;render();const next=main.querySelectorAll('#mug-products [data-set="sku"]')[before];next?.focus({preventScroll:true});next?.scrollIntoView({block:'nearest'});break}
case z10:query='';series='';q0=12;render({focus:{selector:'#mug-search',range:[0,0,'none']}});break;
case 'zoomMug':zoomMug();break;
case 'closeZoom':closeZoom();break;
case 'previewFile':{const i=Number(t.dataset.index);if(files[i]?.url){q1=i;render();live.textContent=$('#preview-file-label')?.textContent||''}break}
case 'edit':editRow(id);break;
case 'delete':removeRow(id);break;
case zy:{const i=Number(t.dataset.index),f=files[i];if(f&&!cart.some(r=>r.files.includes(f)))M.release(f);files.splice(i,1);copies.splice(i,1);if(q2)q3.splice(i,1);for(const map of [qc,q5]){const old={...map};Object.keys(map).filter(k=>k.startsWith(zp)).forEach(k=>delete map[k]);for(let j=0;j<files.length;j++){const from=zp+(j>=i?j+1:j);if(Object.hasOwn(old,from))map[zp+j]=old[from]}}if(q1>=i)q1=Math.max(0,q1-1);message='Файл удалён. В позиции осталось: '+files.length+'.';render();break}
case 'acceptCount':expected=0;render();break;
case 'confirmCopies':if(files.length&&(!expected||files.length===expected)&&q4()){q2=false;q3=[];render()}else if(!files.length||expected&&files.length!==expected)warn('Сначала восстановите файлы.');break;
case 'review':go(4);break;
case 'extra':if(q4()){extra=!extra;render()}break;
case 'easyPro':if(q4()){easy=false;go(1)}break;
case 'easyAll':if(q4()){easy=false;go(0)}break;
case 'send':if(easy&&!q4())break;channel=easy&&location.href.startsWith(FMTransfer.publicPage)?'bot':delivery().mode===zc?zc:z19;go(5);break;
case 'copy':{const ta=$(z12);ta.focus();ta.select();try{await navigator.clipboard.writeText(ta.value);message='Задание скопировано. Оно не отправлено.'}catch(_){message='Текст выделен; скопируйте его вручную.'}render();const area=$(z12);area?.focus();area?.select();break}
case 'reopen':{try{sessionStorage.removeItem(z8);render()}catch(_){warn('Браузер ограничивает доступ к черновику.')}break}
case 'transfer':{try{const p=delivery();if(p.mode!==zc)throw Error(p.reason);if(qp())throw Error('Сначала проверьте ранее открытую форму.');const url=FMTransfer.makeURL(easy?[row()]:cart,easy);sessionStorage.setItem(z8,'1');if(location.origin==='https://fotomag-izhevsk.dynv6.net:8443'){location.assign(url)}else{window.open(url,'_blank','noopener,noreferrer');message='Не открылась AGFA? Выберите чат.';render()}}catch(e){warn(e.message)}break}
case 'clearBroken':{if(!window.confirm('Удалить непроверенный черновик и начать новый? Это действие не отменяет отправленные заявки.'))break;try{sessionStorage.removeItem(M.key);draftBroken=false;remember();render()}catch(_){warn('Хранилище недоступно')}break}
}
});
async function start(){
try{
const [a,b]=await Promise.all([fetch('../../assets/mug-catalog.json',{cache:'no-store'}),fetch('../../souvenirs.html',{cache:'no-store'})]);if(!a.ok||!b.ok)throw Error('Справочники недоступны');
const j=await a.json(),doc=new DOMParser().parseFromString(await b.text(),'text/html');M.setCatalog(j.items,[...doc.querySelectorAll('input[name=gift]')].map(e=>e.value));
try{
let q12=false;const saved=sessionStorage.getItem(M.key);
let pending=sessionStorage.getItem(qn);
if(saved){
const restored=M.restore(saved),raw=JSON.parse(saved);
if(raw.mugPending&&pending){const p=JSON.parse(pending);if(p.base===saved&&p.active?.service===za&&p.active.cfg?.sku===''){Object.assign(raw,p);pending=null}}
const current=raw.active?M.restore(JSON.stringify({version:2,rows:[raw.active]}),true)[0]:null;
if(current&&raw.edit!==null&&!restored.some(r=>r.id===raw.edit))throw Error('Редактируемая позиция не найдена');
q12=raw.easy===true;cart=restored;seq=Math.max(0,...cart.map(x=>x.id));step=cart.length?3:0;
message=cart.length?qg:'';
if(current){active=true;service=current.service;cfg=current.cfg;expected=current.fileCount;hadNotes=current.hadNotes;edit=raw.edit;q3=cfg.individual?[...current.fileCopies]:[];q2=cfg.individual&&expected>0;step=1;message=qg}
}
if(pending)message+=' Незавершённый выбор кружки задайте заново.';
if(location.hash==='#easy'&&!cart.length&&(!active||q12&&expected===0&&[z2,z4].includes(service)&&!cfg.individual&&!hadNotes)){
easy=true;step=2;active=true;message='';extra=cfg.lam>0||cfg.pages!==''||cfg.sides!=='Односторонняя'||cfg.scale!=='Вписать в лист'||cfg.framing!==zx;
}
}catch(_){draftBroken=true}
const safeCfg=c=>{const {notes,...safe}=c;return safe};
window.FMProState=Object.freeze({read:()=>({step,active,service,cfg:safeCfg(cfg),edit,fileCount:expected||files.length,actualFiles:files.length,copies:[...copies],query,series,catalogShown:q0,draftBroken,pendingEntry:pendingEntry?{service:pendingEntry.service,cfg:{...pendingEntry.cfg}}:null,cart:cart.map(r=>({id:r.id,service:r.service,cfg:safeCfg(r.cfg),fileCount:r.fileCount,actualFiles:r.files.length,fileCopies:[...r.fileCopies]})),total:M.totals(cart)})});
if(!qs())render();
initHistory();
window.addEventListener('hashchange',qs);
}catch(e){main.textContent='Smart Order остановлен: '+e.message;foot.hidden=true}
}
void start();
})();
