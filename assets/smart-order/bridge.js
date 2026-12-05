/* FotoMag Smart Order: conservative adapter from the approved cart schema.
 * No API calls, no payment, no messages, no customer data persistence.
 * A direct handoff must preserve every production-relevant setting or be refused. */
(function(root){
'use strict';
const map=(v,values)=>Object.hasOwn(values,v)?values[v]:null;
const integer=(n,min,max)=>Number.isInteger(n)&&n>=min&&n<=max;
const manual=reason=>({mode:'human',reason});
const paper={'Глянцевая':'glossy','Матовая':'matte'};
const framing={'Целиком с полями':'fit','По формату с обрезкой':'crop'};
const color={'Чёрно-белая':'mono','Цветная':'color'};
const sides={'Односторонняя':'single','Двусторонняя':'duplex'};
const scale={'100%':'actual','Вписать в лист':'fit'};
function pages(v){
 if(typeof v!=='string'||v.length>80)return null;
 const s=v.trim().replace(/\s*([,–-])\s*/g,'$1').replace(/–/g,'-');
 if(!s)return '';
 if(!/^[1-9]\d{0,3}(?:-[1-9]\d{0,3})?(?:,[1-9]\d{0,3}(?:-[1-9]\d{0,3})?)*$/.test(s))return null;
 return s.split(',').every(p=>{const [a,b]=p.split('-');return !b||Number(a)<=Number(b)})?s:null;
}
function plan(cart){
 if(!Array.isArray(cart)||cart.length!==1)return manual('Смешанную корзину должен подтвердить сотрудник.');
 const row=cart[0], c=row?.cfg;
 if(!c||!integer(c.copies,1,999)||!integer(row.fileCount,1,10))
   return manual('Уточните количество и состав файлов.');
 // No free-form text is moved into a browser draft or URL by this adapter.
 if(typeof c.notes!=='string'||c.notes.trim())return manual('Сохраните пожелания при личном обращении; автоматический перенос текста отключён.');
 let kind,format='35x45',printOptions={},comment='',known=null;
 if(row.service==='photos'){
   kind='photos';
   const p=map(c.paper,paper),f=map(c.framing,framing);
   if(!['10x15','15x21','21x30'].includes(c.format)||!p||!f||!['Струйная','Сублимационная'].includes(c.method))
     return manual('Параметры фотопечати требуют уточнения.');
   if(c.individual!==false)return manual('Индивидуальное количество отпечатков нужно подтвердить отдельно.');
   printOptions={format:c.format,paper:p,framing:f,copies:c.copies};
   // Existing receiver supports structured common settings and a comment.
   // The method is communicated explicitly as a canonical instruction, not a new backend field.
   comment='Способ печати: '+c.method;
   if(c.format==='10x15')known=row.fileCount*c.copies*(c.method==='Струйная'?root.FMPrices.inkjet10x15:root.FMPrices.dye10x15);
 }else if(row.service==='id'){
   kind='id450';
   if(row.fileCount!==1||c.copies!==1||!['35x45','3x4','4x6'].includes(c.idFormat))
     return manual('В действующей форме: один снимок, один комплект; остальные варианты через сотрудника.');
   format=c.idFormat;known=root.FMPrices.id450;
 }else if(row.service==='documents'){
   kind='documents';
   const col=map(c.color,color),side=map(c.sides,sides),sc=map(c.scale,scale),pg=pages(c.pages);
   if(c.docFormat!=='A4'||c.lam!==0||!col||!side||!sc||pg===null)
     return manual('A3, ламинацию или нестандартные параметры согласуйте с сотрудником.');
   printOptions={color:col,sides:side,scale:sc,copies:c.copies};
   if(pg)printOptions.pages=pg;
 }else return manual('Для этой услуги действует маршрут обращения к сотруднику.');
 return {mode:'direct',known,fields:{kind,format,printOptions,comment},fileCount:row.fileCount};
}
const api=Object.freeze({plan});
if(typeof module==='object'&&module.exports)module.exports=api;
else root.FotoMagSmartBridge=api;
})(typeof window!=='undefined'?window:globalThis);
