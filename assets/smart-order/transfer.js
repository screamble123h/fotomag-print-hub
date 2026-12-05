/* Strict, non-secret handoff envelope. A fragment is not an authorization token. */
(() => {
'use strict';
const prefix='#fm43=';
const fields={
 photos:['format','paper','method','framing','copies','individual'],
 id:['idFormat','copies'],
 documents:['docFormat','color','sides','scale','pages','lam','copies']
};
const publicPage='https://screamble123h.github.io/fotomag-print-hub/assets/smart-order/index.html';
const lanPage='https://fotomag-izhevsk.dynv6.net:8443/assets/smart-order/index.html';
const receivePage='https://fotomag-izhevsk.dynv6.net:8443/assets/smart-order/receive.html';
const sourceAllowed=()=>[publicPage,lanPage].includes(location.origin+location.pathname)&&!location.search;
const receiverAllowed=()=>location.origin+location.pathname===receivePage&&!location.search;
function pack(cart){
 const planned=FotoMagSmartBridge.plan(cart);
 if(planned.mode!=='direct')throw Error(planned.reason);
 const r=cart[0],keys=fields[r.service];if(!keys)throw Error('Маршрут недоступен');
 return {v:1,s:r.service,n:r.fileCount,c:Object.fromEntries(keys.map(k=>[k,r.cfg[k]]))};
}
function unpack(hash){
 if(typeof hash!=='string'||!hash.startsWith(prefix)||hash.length>2000)throw Error('Неверный формат перехода');
 const data=JSON.parse(decodeURIComponent(hash.slice(prefix.length)));
 if(!data||Object.keys(data).sort().join(',')!=='c,n,s,v'||data.v!==1||
 !Object.hasOwn(fields,data.s)||!data.c||typeof data.c!=='object'||Array.isArray(data.c)||
 Object.keys(data.c).sort().join(',')!==fields[data.s].slice().sort().join(','))throw Error('Недопустимый состав параметров');
 const row={service:data.s,fileCount:data.n,cfg:{...data.c,notes:''}};
 const result=FotoMagSmartBridge.plan([row]);
 if(result.mode!=='direct')throw Error(result.reason);
 return {row,result};
}
function makeURL(cart){
 if(!sourceAllowed())throw Error('Smart Order открыт не по официальному адресу.');
 const url=new URL(receivePage);
 url.hash=prefix.slice(1)+encodeURIComponent(JSON.stringify(pack(cart)));
 unpack(url.hash);return url.href;
}
window.FMTransfer=Object.freeze({prefix,pack,unpack,makeURL,sourceAllowed,receiverAllowed,publicPage,lanPage,receivePage});
})();