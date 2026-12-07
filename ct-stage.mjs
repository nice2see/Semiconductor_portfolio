// All displayed values are saved, aggregated errors; this reader does not fit a model.
const d=JSON.parse(document.getElementById('stage-data').textContent);
const wave=document.getElementById('wave'),stage=document.getElementById('stage'),lang=document.getElementById('lang');
const alternate=lang.getAttribute('href'),primary='750.38',stages=['avg','1','2','3','4'];
const rows=[...document.querySelectorAll('[data-row]')],bars=[...document.querySelectorAll('.brow')];
const has=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
function fromHash(){
  const p=new URLSearchParams(location.hash.slice(1));
  if(!location.hash||(!p.has('w')&&!p.has('s')))return [primary,'avg',false];
  const w=p.get('w'),s=p.get('s');
  if(!has(d.arrays,w)||!stages.includes(s)||p.getAll('w').length!==1||p.getAll('s').length!==1)return [primary,'avg',true];
  return [w,s,false];
}
function render(w,s,invalid=false){
  wave.value=w;stage.value=s;
  const cap=d.scales[w],out=s==='avg'?d.means[w]:d.arrays[w][Number(s)-1],t=d.t;
  const line=w==='all'?t.all:w+' nm',dir=s==='avg'?t.avg:t.dir+' '+s;
  document.getElementById('current').textContent=(invalid?t.bad+' ':'')+line+' · '+dir;
  bars.forEach((b,j)=>{b.querySelector('strong').textContent=out[j].toFixed(2)+'%';b.querySelector('i').style.width=(out[j]*100/cap)+'%';});
  document.getElementById('axis').textContent=t.range+': 0 ~ '+cap+'%';
  for(const r of rows){
    const id=r.dataset.row,data=id==='avg'?d.means[w]:d.arrays[w][Number(id)-1];
    [...r.querySelectorAll('td')].forEach((cell,j)=>cell.textContent=data[j].toFixed(2)+'%');
    r.classList.toggle('picked',s===id);
    if(s===id)r.setAttribute('aria-current','true');else r.removeAttribute('aria-current');
    r.querySelector('.row-note').textContent=s===id?t.selected:'';
  }
  for(const marker of document.querySelectorAll('[data-marker]'))marker.classList.toggle('withheld',marker.dataset.marker===s);
  document.getElementById('schematic-text').textContent=s==='avg'?t.schematicAll:t.schematicOne+': '+s+'.';
  const isDefault=w===primary&&s==='avg';
  lang.setAttribute('href',alternate+(isDefault?'':'#w='+encodeURIComponent(w)+'&s='+s));
}
function changed(){
  const w=wave.value,s=stage.value,next='#w='+encodeURIComponent(w)+'&s='+s;
  if(location.hash!==next){
    try{history.pushState(null,'',next);}catch{location.hash=next;}
  }
  render(w,s);
}
function restore(){render(...fromHash());}
wave.addEventListener('change',changed);stage.addEventListener('change',changed);
window.addEventListener('hashchange',restore);window.addEventListener('pageshow',restore);window.addEventListener('popstate',restore);
restore();document.getElementById('controls').hidden=false;
