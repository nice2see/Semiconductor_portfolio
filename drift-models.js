(function(){
 const $=id=>document.getElementById(id),bundle=JSON.parse($('drift-data').textContent);
 const {grid,t,models}=bundle,qs=['condition','severity','family'],sels=qs.map($),other=$('lang'),base=other.getAttribute('href'),rows=Array.from(document.querySelectorAll('tr[data-model]'));
 const valid=(el,v)=>Array.from(el.options).some(o=>o.value===v);
 const rate=v=>(v*100).toFixed(2)+'%';
 function render(read,write){
  const url=new URL(location.href),state=new URLSearchParams();
  if(read)sels.forEach((s,i)=>{const v=url.searchParams.get(qs[i]);s.value=valid(s,v)?v:s.dataset.def;});
  sels.forEach((s,i)=>{if(s.value!==s.dataset.def)state.set(qs[i],s.value);});
  const [cond,sev,fam]=sels.map(s=>s.value),measure=fam==='all'?sev+'_recall':sev+'_'+fam;
  const lab=sels.map(s=>s.options[Array.from(s.options).findIndex(o=>o.value===s.value)].textContent).join(' · ');
  const g=grid[cond],focus=g[models[0]],primary=focus[measure],falseAlarm=focus.false_alarm;
  for(const row of rows){const v=g[row.dataset.model];
   for(const [cls,m] of [['fp','false_alarm'],['rec',measure]]){
    const cell=row.querySelector('.'+cls),a=v[m];
    cell.querySelector('strong').textContent=rate(a[0]);
    cell.querySelector('i').style.width=rate(a[0]);cell.querySelector('.range').textContent=rate(a[1])+' ~ '+rate(a[2]);
   }
  }
  $('conditions').textContent=lab+' · '+t.den.replace('{normal}',falseAlarm[3]).replace('{shift}',primary[3]);
  $('verdict').textContent=t.selected.replace('{new}',rate(primary[0])).replace('{pca}',rate(g.noise_means_pca[measure][0])).replace('{fp}',rate(falseAlarm[0])).replace('{pca_fp}',rate(g.noise_means_pca.false_alarm[0]));
  $('takeaway').textContent=t.notes[fam];
  const single=$('single-case');
  if(single){
   const id=fam==='all'?'density':fam,condition=bundle.conditions.find(c=>c.id===cond);
   const key=['maxwell_fixed',id,sev+'_unseen',condition.structure,condition.rho,condition.sigma,20261010,0].join('~');
   single.setAttribute('href',single.dataset.page+'?'+new URLSearchParams({case:key})+'#lab');
   single.textContent=t.single.replace('{family}',t.families[id]);
  }
  other.setAttribute('href',base+(state.size?'?'+state:''));
  if(write){url.search=state.toString();try{if(location.href!==url.href)history.pushState(null,'',url.href);}catch(e){/* Some file viewers do not permit history changes. */}}
 }
 $('controls').hidden=false;for(const s of sels)s.addEventListener('change',()=>render(false,true));window.addEventListener('popstate',()=>render(true,false));render(true,false);
})();
