(function(){
 const root=document.querySelector('#lab'),c=document.querySelector('#shape'),n=document.querySelector('#noise'),other=document.querySelector('#lang'),panels=Array.from(document.querySelectorAll('[data-key]')),base=other.getAttribute('href'),valid=(el,x)=>Array.from(el.options).some(o=>o.value===x);
 function apply(read,write){
  const url=new URL(location.href);
  if(read){const shape=url.searchParams.get('shape'),noise=url.searchParams.get('noise');c.value=valid(c,shape)?shape:c.dataset.def;n.value=valid(n,noise)?noise:n.dataset.def;}
  const key=c.value+'-'+n.value;let panel=panels.find(x=>x.dataset.key===key);if(!panel)return;
  panels.forEach(p=>{p.hidden=p!==panel});document.querySelector('#announcement').textContent=panel.querySelector('h3').textContent+' · '+panel.querySelector('.result').textContent;
  const params=new URLSearchParams();if(c.value!==c.dataset.def)params.set('shape',c.value);if(n.value!==n.dataset.def)params.set('noise',n.value);
  other.setAttribute('href',base+(params.size?'?'+params:''));
  if(write){url.search=params.toString();try{if(url.href!==location.href)history.pushState(null,'',url.href);}catch(e){/* Local-file viewers can still switch cases. */}}
 }
 root.querySelector('.selectors').hidden=false;
 c.addEventListener('change',()=>apply(false,true));n.addEventListener('change',()=>apply(false,true));window.addEventListener('popstate',()=>apply(true,false));apply(true,false);
})();
