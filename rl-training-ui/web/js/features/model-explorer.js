import { enhanceSelects } from '../components/select.js';
export function createModelExplorer(host){
 let part='all';
 function tab(name){
  host.querySelectorAll('[data-md-tab]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.mdTab===name)));
  host.querySelectorAll('[data-md-panel]').forEach(p=>p.hidden=p.dataset.mdPanel!==name);
 }
 function filter(){
  const search=host.querySelector('#md-search')?.value.trim().toLowerCase()||'',kind=host.querySelector('#md-kind')?.value||'all';let count=0;
  host.querySelectorAll('[data-joint-index]').forEach(card=>{card.hidden=(part!=='all'&&card.dataset.part!==part)||(kind!=='all'&&card.dataset.kind!==kind)||!card.dataset.search.includes(search);if(!card.hidden)count++;});
  host.querySelectorAll('[data-joint-section]').forEach(s=>s.hidden=!Array.from(s.querySelectorAll('[data-joint-index]')).some(c=>!c.hidden));
  host.querySelectorAll('.joint-region-tabs [data-md-region]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mdRegion===part)));
  const label=host.querySelector('#md-count');if(label)label.textContent=`${count} 个关节`;const empty=host.querySelector('#md-empty');if(empty)empty.hidden=count!==0;
 }
 function click(e){const t=e.target.closest('[data-md-tab]'),r=e.target.closest('[data-md-region]');if(t)tab(t.dataset.mdTab);if(r){part=r.dataset.mdRegion;tab('joints');filter();}}
 function input(e){if(['md-search','md-kind'].includes(e.target.id))filter();}
 host.addEventListener('click',click);host.addEventListener('input',input);host.addEventListener('change',input);
 return {reset(){part='all';tab('joints');enhanceSelects(host);},destroy(){host.removeEventListener('click',click);host.removeEventListener('input',input);host.removeEventListener('change',input);}};
}
