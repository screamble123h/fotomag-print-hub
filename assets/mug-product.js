/* The catalogue and Smart Order share the same product identity and search rules. */
(() => {
'use strict';
const canonicalBase='https://screamble123h.github.io/fotomag-print-hub/';
const itemKey=p=>p.sku||'classic';
function productColor(p){
 if(!p.sku)return 'белая';
 const m=p.name.toLowerCase().match(/белая\s*[/]\s*(белая|голубая|красная|розовая|черная|чёрная|желтая|жёлтая|зелёная|зеленая)/i);
 return m?'белая / '+m[1]:(p.color||'Цвет уточняется');
}
function searchText(value){
 return String(value??'').toLowerCase().replaceAll('ё','е').trim().replace(/\s+/g,' ');
}
function matchesProduct(product,query){
 const fields=[product.name,itemKey(product),product.series,product.color];
 const terms=searchText(query).split(' ');
 const haystack=fields.map(searchText).join(' ');
 return terms.every(term=>haystack.includes(term));
}
function productURL(p,base=canonicalBase){
 const url=new URL('mugs.html',base);url.search='';url.hash='';
 url.searchParams.set('sku',itemKey(p));return url.href;
}
const api=Object.freeze({itemKey,productColor,searchText,matchesProduct,productURL});
if(typeof module==='object'&&module.exports&&typeof document==='undefined')module.exports=api;
else window.FMMugProduct=api;
})();
