/* Entry context only: no files, contact details, receipt or production operation. */
(() => {
'use strict';
const prefix='#fm431=';
const fields=Object.freeze({
 photos:['format','paper','method','framing','copies'],
 id:['idFormat','copies'],
 documents:['docFormat','color','sides','scale','pages','lam','copies']
});
const error='Не удалось проверить параметры перехода. Ваш текущий заказ сохранён; выберите услугу вручную.';
function validate(data){
 if(!data||typeof data!=='object'||Array.isArray(data)||Object.keys(data).sort().join(',')!=='c,s,v'||data.v!==1||
 !Object.hasOwn(fields,data.s)||!data.c||typeof data.c!=='object'||Array.isArray(data.c))throw Error(error);
 const allowed=fields[data.s],cfg={};
 for(const [key,value] of Object.entries(data.c)){
  if(!allowed.includes(key))throw Error(error);
  cfg[key]=value;
 }
 // Validate each allowlisted value against the existing domain model.
 const checked=FMPro.config({...FMPro.def(),...cfg});
 return {service:data.s,cfg:Object.fromEntries(Object.keys(cfg).map(k=>[k,checked[k]]))};
}
function parse(hash){
 if(typeof hash!=='string'||!hash.startsWith(prefix)||hash.length>2000)throw Error(error);
 const raw=decodeURIComponent(hash.slice(prefix.length)),data=JSON.parse(raw);
 // Producer uses canonical JSON. This also rejects duplicate keys, including nested keys.
 if(JSON.stringify(data)!==raw)throw Error(error);
 return validate(data);
}
function encode(service,cfg={}){
 const checked=validate({v:1,s:service,c:cfg});
 const hash=prefix+encodeURIComponent(JSON.stringify({v:1,s:checked.service,c:checked.cfg}));
 parse(hash);return hash;
}
function consume(){
 const hash=location.hash;
 if(!hash.startsWith(prefix))return null;
 try{
  if(!FMTransfer.sourceAllowed())throw Error(error);
  history.replaceState(history.state,'',location.pathname);
  return parse(hash);
 }catch(_){return {error}}
}
window.FMEntry=Object.freeze({prefix,parse,encode,consume});
})();
