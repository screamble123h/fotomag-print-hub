(() => {
'use strict';
const get=id=>document.getElementById(id);
const msg=get('receive-message'),btn=get('receive-accept'),summary=get('receive-summary'),list=get('receive-fields'),existing=get('receive-existing');
const key='fotomag.order.v1', q0='fotomag.smart.active.43', reset=get('receive-reset');
const label={photos:'Фотопечать',id450:'Фото на документы',documents:'Печать документов'};
const values={format:'Формат',paper:'Бумага',framing:'Размещение',copies:'Экземпляров каждого файла',color:'Цветность',sides:'Стороны',scale:'Масштаб',pages:'Страницы'};
const human={glossy:'Глянцевая',matte:'Матовая',fit:'Целиком / вписать',crop:'С обрезкой',mono:'Чёрно-белая',color:'Цветная',single:'Односторонняя',duplex:'Двусторонняя',actual:'100%','10x15':'10×15 см','15x21':'15×21 см','21x30':'21×30 см','35x45':'35×45 мм · 8 шт.','3x4':'30×40 мм · 6 шт.','4x6':'40×60 мм · 4 шт.'};
function line(k,v){const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=k;dd.textContent=String(v);list.append(dt,dd)}
function stop(text,hasExisting=false){msg.textContent=text;btn.disabled=true;existing.hidden=!hasExisting}
try{
if(!FMTransfer.receiverAllowed())throw Error('Форма открыта не по официальному адресу AGFA.');
const hash=location.hash;history.replaceState(null,'',location.pathname);
const incoming=FMTransfer.unpack(hash);
const {row,result}=incoming,f=result.fields;
const tab=window.FotoMagOrderSession,options=window.FotoMagPrintOptions;
if(!tab||!options)throw Error('Штатный механизм черновика недоступен.');
const sanitized=options.sanitize(f.kind,f.printOptions);
if(Object.entries(f.printOptions).some(([k,v])=>sanitized[k]!==v))throw Error('Форма не поддерживает все параметры.');
line('Услуга',label[f.kind]);line(row.fileCount?'Файлов было выбрано':'Файлы',row.fileCount||'Выберите в форме');
if(f.kind==='id450')line('Комплект',human[f.format]);
for(const [k,v] of Object.entries(f.printOptions))line(values[k]||k,human[v]||v);
if(f.comment)line('Способ печати',row.cfg.method);
const quantity=f.kind==='photos'?'; отпечатков '+row.fileCount*row.cfg.copies:f.kind==='id450'?'; комплект '+({'35x45':8,'3x4':6,'4x6':4}[f.format])+' шт.':'; экземпляров каждого документа '+row.cfg.copies;
const plan=row.fileCount?'Smart Order: исходников '+row.fileCount+quantity+'; '+(result.known===null?'стоимость уточним':'предварительно '+result.known+' ₽')+'.':'Smart Order: число исходников при выборе файлов.';
f.comment=[f.comment,plan].filter(Boolean).join('\n');
if(result.known!==null)line('Предварительная стоимость',result.known.toLocaleString('ru-RU')+' ₽');
else line('Стоимость',!row.fileCount&&f.kind==='photos'&&row.cfg.format==='10x15'?(row.cfg.method==='Струйная'?35:55)+' ₽/отпечаток':'Цену уточним');
if(!row.fileCount)summary.querySelector('p').textContent='Выберите файлы в следующей форме, проверьте параметры и дайте согласие. Заказ ещё не отправлен.';
summary.hidden=false;
if(!navigator.locks||!tab.saveSmart){stop('Браузер не поддерживает безопасный импорт. Используйте обычную форму или сотрудника.');existing.hidden=false;return}
function available(){
reset.hidden=true;
if(sessionStorage.getItem(key)!==null){stop('В этой вкладке уже есть заказ или черновик. Он не изменён.',true);return}
if(localStorage.getItem(q0)!==null){stop('В другой вкладке мог быть начат заказ Smart Order. Сначала проверьте его квитанцию.');reset.hidden=false;return}
msg.textContent='Параметры проверены. Подтвердите их перед открытием формы.';btn.disabled=false;
}
available();
window.addEventListener('storage',e=>{if(e.key===q0)available()});
reset.addEventListener('click',async()=>{
try{await navigator.locks.request(q0,()=>{
if(sessionStorage.getItem(key)!==null){available();return}
localStorage.removeItem(q0);available()
})}catch(e){stop(e.message)}
});
btn.addEventListener('click',async()=>{
btn.disabled=true;
try{await navigator.locks.request(q0,()=>{
if(sessionStorage.getItem(key)!==null||localStorage.getItem(q0)!==null){available();return}
localStorage.setItem(q0,'1');
if(tab.saveSmart(f,row.fileCount)!==true||tab.capture(f,!!row.fileCount)!==true)throw Error('Браузер не сохранил параметры.');
const saved=tab.read();
if(!saved||saved.kind!==f.kind||saved.format!==f.format||saved.comment!==f.comment||Object.entries(f.printOptions).some(([k,v])=>saved.printOptions?.[k]!==v))
throw Error('Записанные параметры не совпали. Откройте имеющийся черновик и проверьте их.');
const dest=new URL('https://fotomag-izhevsk.dynv6.net:8443/');
dest.searchParams.set('kind',f.kind);if(f.kind==='id450')dest.searchParams.set('format',f.format);
dest.hash='send-files';location.assign(dest.href);
})}catch(e){stop(e.message)}
});
}catch(e){stop('Переход отклонён: '+e.message)}
})();
