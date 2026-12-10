(() => {
'use strict';
const z0="copies",z1="direct";
const prefix='#fm43=';
const fields={
photos:['format','paper','method','framing',z0,'individual'],
id:['idFormat',z0],
documents:['docFormat','color','sides','scale','pages','lam',z0]
};
const publicPage='https://screamble123h.github.io/fotomag-print-hub/assets/smart-order/index.html';
const lanPage='https://fotomag-izhevsk.dynv6.net:8443/assets/smart-order/index.html';
const q0='https://fotomag-izhevsk.dynv6.net:8443/assets/smart-order/receive.html';
const sourceAllowed=()=>[publicPage,lanPage].includes(location.origin+location.pathname)&&!location.search;
const receiverAllowed=()=>location.origin+location.pathname===q0&&!location.search;
function pack(cart){
const planned=FotoMagSmartBridge.plan(cart);
if(planned.mode!==z1)throw Error(planned.reason);
const r=cart[0],keys=fields[r.service];if(!keys)throw Error('Маршрут недоступен');
return {v:1,s:r.service,n:r.fileCount,c:Object.fromEntries(keys.map(k=>[k,r.cfg[k]]))};
}
function q1(r){
if(!['photos','documents'].includes(r.service)||r.fileCount!==0)return {mode:'human',reason:'Используйте полное оформление.'};
return FotoMagSmartBridge.plan([{...r,fileCount:1}]);
}
function unpack(hash){
if(typeof hash!=='string'||!hash.startsWith(prefix)||hash.length>2000)throw Error('Неверный формат перехода');
const data=JSON.parse(decodeURIComponent(hash.slice(prefix.length)));
if(!data||Object.keys(data).sort().join(',')!=='c,n,s,v'||![1,2].includes(data.v)||
!Object.hasOwn(fields,data.s)||!data.c||typeof data.c!=='object'||Array.isArray(data.c)||
Object.keys(data.c).sort().join(',')!==fields[data.s].slice().sort().join(','))throw Error('Недопустимый состав параметров');
const row={service:data.s,fileCount:data.n,cfg:{...data.c,notes:''}};
if(data.v===2&&(data.n!==0||!['photos','documents'].includes(data.s)))throw Error('Неверный быстрый заказ');
const result=data.v===2?q1(row):FotoMagSmartBridge.plan([row]);
if(result.mode!==z1)throw Error(result.reason);
if(data.v===2){result.known=null;result.fileCount=0}
return {row,result};
}
function makeURL(cart,quick=false){
if(!sourceAllowed())throw Error('Smart Order открыт не по официальному адресу.');
const url=new URL(q0);
const data=pack(quick?[{...cart[0],fileCount:1}]:cart);
if(quick){if(cart.length!==1||q1(cart[0]).mode!==z1)throw Error('Проверьте параметры');data.v=2;data.n=0}
url.hash=prefix.slice(1)+encodeURIComponent(JSON.stringify(data));
unpack(url.hash);return url.href;
}
window.FMTransfer=Object.freeze({prefix,pack,unpack,makeURL,planOptions:q1,sourceAllowed,receiverAllowed,publicPage,lanPage,receivePage:q0});
})();
