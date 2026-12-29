'use strict';
const grid = document.getElementById('projectGrid');
const query = document.getElementById('projectSearch');
const count = document.getElementById('resultsCount');
const filters = document.getElementById('filters');
const dialog = document.getElementById('projectDialog');
const dialogContent = document.getElementById('dialogContent');
const menu = document.getElementById('menuBtn');
const nav = document.getElementById('navigation');
let projects = [], selected = 'all', lastFocus;
const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const external = 'target="_blank" rel="noopener noreferrer"';
function cover(p) {
  return '<div class="cover '+esc(p.style)+'"><div class="cover-top"><span class="cover-label">'+esc(p.type.split(' · ')[0])+'</span><span class="cover-status">'+(p.demo?'<i></i>Live demo':p.id==='vahan'?'Build guide':'Case study')+'</span></div><div class="fact-row">'+p.facts.map(f=>'<div class="fact"><strong>'+esc(f[0])+'</strong><span>'+esc(f[1])+'</span></div>').join('')+'</div><div class="flow">'+p.workflow.map(s=>'<span>'+esc(s)+'</span>').join('<b aria-hidden="true">→</b>')+'</div></div>';
}
function tags(p){return '<div class="tags">'+p.tags.map(t=>'<span class="tag">'+esc(t)+'</span>').join('')+'</div>'}
function card(p){
  return '<article class="project" data-id="'+esc(p.id)+'">'+cover(p)+'<div class="project-body"><p class="project-type">'+esc(p.type)+'</p><h3>'+esc(p.title)+'</h3><p class="subtitle">'+esc(p.subtitle)+'</p><p class="summary">'+esc(p.summary)+'</p>'+tags(p)+'<div class="project-actions"><button class="card-action project-detail" data-project="'+esc(p.id)+'" aria-label="Read case study: '+esc(p.title)+'">Case study <span aria-hidden="true">→</span></button><a class="card-action source" href="'+esc(p.source)+'" '+external+' aria-label="View source: '+esc(p.title)+'">Source ↗</a>'+(p.demo?'<a class="card-action live" href="'+esc(p.demo)+'" '+external+' aria-label="Launch demo: '+esc(p.title)+'">Live demo ↗</a>':'')+'</div></div></article>';
}
function render(){
  const search = query.value.trim().toLowerCase();
  const words = search.split(/\s+/).filter(Boolean);
  const items = projects.filter(p=>(selected==='all'||p.categories.includes(selected))&&words.every(w=>[p.title,p.subtitle,p.type,p.summary,...p.tags,...p.categories].join(' ').toLowerCase().includes(w)));
  count.textContent = items.length+' '+(items.length===1?'project':'projects');
  grid.innerHTML = items.length?items.map(card).join(''):'<div class="empty"><strong>No matching projects.</strong><p>Try another search or category.</p><button class="filter active" id="resetFilters">Show all projects</button></div>';
}
filters.addEventListener('click',e=>{
  const button=e.target.closest('button[data-filter]'); if(!button)return;
  selected=button.dataset.filter;
  for(const b of filters.querySelectorAll('button')){b.classList.toggle('active',b===button);b.setAttribute('aria-pressed',String(b===button));}
  render();
});
query.addEventListener('input',render);
function openProject(id){
  const p=projects.find(x=>x.id===id); if(!p)return;
  lastFocus=document.activeElement;
  dialogContent.innerHTML='<p class="project-type">'+esc(p.type)+'</p><h2 id="dialogTitle">'+esc(p.title)+'</h2><p class="subtitle">'+esc(p.subtitle)+'</p>'+cover(p)+tags(p)+[['Problem',p.problem],['Approach',p.approach],['Results & limitations',p.result]].map(s=>'<section class="dialog-section"><h3>'+esc(s[0])+'</h3><p>'+esc(s[1])+'</p></section>').join('')+'<div class="dialog-footer"><a class="btn outline" href="'+esc(p.source)+'" '+external+'>View source ↗</a>'+(p.demo?'<a class="btn primary" href="'+esc(p.demo)+'" '+external+'>Launch demo ↗</a>':'')+'</div>';
  dialog.showModal(); document.body.classList.add('modal-open'); document.getElementById('closeDialog').focus();
}
grid.addEventListener('click',e=>{
  const detail=e.target.closest('[data-project]'); if(detail)openProject(detail.dataset.project);
  if(e.target.id==='resetFilters'){query.value='';filters.querySelector('[data-filter="all"]').click();}
});
document.getElementById('closeDialog').addEventListener('click',()=>dialog.close());
dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close()});
dialog.addEventListener('close',()=>{document.body.classList.remove('modal-open');lastFocus?.focus()});
menu.addEventListener('click',()=>{const open=nav.classList.toggle('open');menu.setAttribute('aria-expanded',String(open));menu.setAttribute('aria-label',open?'Close navigation':'Open navigation')});
nav.addEventListener('click',e=>{if(e.target.closest('a')){nav.classList.remove('open');menu.setAttribute('aria-expanded','false');menu.setAttribute('aria-label','Open navigation')}});
if('IntersectionObserver' in window){
  const navLinks=[...nav.querySelectorAll('a')];
  const observer=new IntersectionObserver(entries=>{for(const entry of entries){if(entry.isIntersecting){navLinks.forEach(a=>a.classList.toggle('current',a.getAttribute('href')==='#'+entry.target.id));}}},{rootMargin:'-15% 0px -60% 0px'});
  for(const link of navLinks){const section=document.querySelector(link.getAttribute('href'));if(section)observer.observe(section);}
}
fetch('projects.json').then(r=>{if(!r.ok)throw Error('Could not load projects');return r.json()}).then(data=>{projects=data;render()}).catch(()=>{grid.innerHTML='<div class="empty">Projects could not be loaded. <a href="https://github.com/ejnaik/ProjectFiles">Browse the source repository</a>.</div>'});
