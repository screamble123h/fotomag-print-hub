(() => {
'use strict';
const choices=[...document.querySelectorAll('input[name="gift"]')];
const field=name=>document.getElementById('gift-'+name);
const chosen=field('chosen'),comment=field('note'),preview=field('request-text');
const email=field('email'),feedback=field('feedback'),clear=field('clear');
function compose(){
const selected=choices.filter(x=>x.checked).map(x=>x.value);
const lines=['Здравствуйте! Интересуют фотосувениры FotoMag:'];
if(selected.length) selected.forEach(x=>lines.push('• '+x));
else lines.push('Подскажите, какие фотосувениры можно заказать.');
const note=comment.value.trim();
if(note)lines.push('Пожелания: '+note);
lines.push('Уточните, пожалуйста, стоимость, сроки и возможность изготовления.');
return {selected,text:lines.join('\n')};
}
const draftKey='fotomag.gifts.v1';
function restore(){
 let saved;
 try {saved=JSON.parse(sessionStorage.getItem(draftKey));} catch {}
 const selected=new Set(Array.isArray(saved?.selected)?saved.selected:[]);
 for(const choice of choices){
  choice.checked=selected.has(choice.value);
  if(choice.checked)choice.closest('details').open=true;
 }
 comment.value=typeof saved?.note==='string'?saved.note.slice(0,500):'';
 update();
}
function save(){
 const selected=update();
 const note=comment.value.slice(0,500);
 try {
  if(selected.length||note)sessionStorage.setItem(draftKey,JSON.stringify({selected,note}));
  else sessionStorage.removeItem(draftKey);
 } catch {feedback.textContent='Черновик не сохранён. Скопируйте запрос.';}
}
function update(){
const state=compose();
chosen.textContent=state.selected.length?'Выбрано: '+state.selected.length+' — '+state.selected.join(', '):'Пока ничего не выбрано';
preview.value=state.text;
email.href='mailto:kodakprint@yandex.ru?subject='+encodeURIComponent('FotoMag — фотосувениры')+'&body='+encodeURIComponent(state.text);
if(clear)clear.hidden=!state.selected.length&&!comment.value;
feedback.textContent='';
return state.selected;
}
choices.forEach(x=>x.addEventListener('change',save));
comment.addEventListener('input',save);
clear?.addEventListener('click',()=>{
 for(const choice of choices)choice.checked=false;
 comment.value='';
 save();
 if(!feedback.textContent)feedback.textContent='Черновик удалён.';
 comment.focus();
});
window.addEventListener('pageshow',event=>{if(event.persisted)restore()});
field('copy').addEventListener('click',async()=>{
try {
await navigator.clipboard.writeText(preview.value);
feedback.textContent='Запрос скопирован. Вставьте его в чат и приложите фото.';
}catch(_){
preview.focus();preview.select();
feedback.textContent='Текст выделен. Скопируйте его вручную.';
}
});
const search=field('search');
const groups=[...document.querySelectorAll('.gift-group')];
let expanded=null;
function filter(){
 const query=search.value.trim().toLowerCase().replaceAll('ё','е');
 if(query&&!expanded)expanded=groups.map(g=>g.open);
 let count=0;
 groups.forEach((group,i)=>{
  let visible=0;
  for(const input of group.querySelectorAll('input')){
   const match=input.value.toLowerCase().replaceAll('ё','е').includes(query);
   (input.closest('.gift-choice-wrap')||input.parentElement).hidden=!match;
   if(match)visible++;
  }
  count+=visible;
  group.hidden=!visible;
  if(query)group.open=!!visible;
  else if(expanded)group.open=expanded[i]||!!group.querySelector(':checked');
 });
 if(!query)expanded=null;
 field('results').textContent=query?(count?'Найдено: '+count:'Совпадений нет. Измените запрос.'):'';
}
search?.addEventListener('input',filter);
restore();if(search)filter();
})();