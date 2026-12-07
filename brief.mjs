// The generated HTML is readable on its own. Enhance the native fragment links.
const chapters=[...document.querySelectorAll('[data-chapter]')];
const regions=new Map([...document.querySelectorAll('[data-outcome]')].map(el=>[el.id,el]));
const first=regions.keys().next().value;
const language=document.querySelector('#switch-lang');
const other=language.getAttribute('href');
const current=(el,key,on)=>on?el.setAttribute('aria-current',key):el.removeAttribute('aria-current');
function render(id){
  const target=regions.get(id)||regions.get(first);
  const section=target.closest('[data-chapter]');
  for(const [k,el] of regions)el.hidden=k!==target.id;
  for(const el of chapters)el.hidden=el!==section;
  for(const a of document.querySelectorAll('[data-nav]'))current(a,'step',a.dataset.nav===section.dataset.chapter);
  for(const a of document.querySelectorAll('[data-choice]'))current(a,'true',a.dataset.choice===target.id);
  language.setAttribute('href',other+(regions.has(id)?'#'+target.id:''));
  return section;
}
const fromURL=()=>location.hash.slice(1);
const scrollToSteps=()=>document.querySelector('#steps').scrollIntoView({block:'start'});
function restore(){
  const id=fromURL();
  render(id);
  if(regions.has(id))scrollToSteps();
}
restore();
document.addEventListener('click',event=>{
  const a=event.target.closest?.('a[data-route]');
  if(!a||event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
  const id=a.hash.slice(1);
  if(!regions.has(id))return;
  event.preventDefault();
  if(id!==fromURL()){
    try{history.pushState(null,'','#'+id);}catch{location.hash=id;}
  }
  const section=render(id);
  if(!a.hasAttribute('data-choice')){
    section.querySelector('h2').focus({preventScroll:true});
    scrollToSteps();
  }
});
window.addEventListener('hashchange',restore);
window.addEventListener('pageshow',restore);
