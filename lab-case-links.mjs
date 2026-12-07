// A case is identified by physical settings and the saved repeat, not its array position.
export function caseKey(c){
  return [c.variant,c.family,c.regime,c.structure,c.rho,c.sigma,c.seed,c.repeat].join('~');
}
export function caseControls(c){
  return {variant:c.variant,family:c.family,regime:c.family==='nominal'?'mild_unseen':c.regime,
    noise:c.structure+':'+c.rho,sigma:String(c.sigma),seed:String(c.seed),repeat:String(c.repeat)};
}
export function matchingPreset(c){
  if(c.variant!=='maxwell_fixed'||c.sigma!==0.01||c.seed!==20261010||c.repeat!==0)return null;
  if(c.structure==='iid'&&c.rho===0){
    if(c.family==='nominal')return 'normal';
    if(c.family==='temperature'&&c.regime==='mild_unseen')return 'drift';
  }
  return c.family==='nominal'&&c.structure==='global_line'&&c.rho===0.5?'correlated':null;
}
export function entry(search,cases){
  const p=new URLSearchParams(search);
  const keys=p.getAll('case'),presets=p.getAll('preset');
  if(!keys.length&&!presets.length)return {preset:'normal'};
  if(keys.length===1&&!presets.length){
    const c=cases.find(c=>caseKey(c)===keys[0]);
    if(c)return {saved:c};
  }
  if(!keys.length&&presets.length===1&&['normal','drift','correlated'].includes(presets[0]))return {preset:presets[0]};
  return {preset:'normal',invalid:true};
}
export function caseURL(base,c){
  const url=new URL(base);
  // Do not share unrelated query strings, visitor identifiers or fragments.
  url.search='';url.searchParams.set('case',caseKey(c));url.hash='lab';return url;
}
export function makeSharing(lang){
  const copy=document.getElementById('copy-case'),status=document.getElementById('link-status'),manual=document.getElementById('manual-link'),language=document.getElementById('lab-language');
  let exact=null;
  const msg=(en,ko)=>lang==='ko'?ko:en;
  copy?.addEventListener('click',async()=>{
    if(!exact)return;
    try{
      await navigator.clipboard.writeText(exact.href);
      status.textContent=msg('Case link copied.','사례 링크를 복사했습니다.');manual.hidden=true;
    }catch{
      manual.hidden=false;manual.value=exact.href;manual.focus();manual.select();
      status.textContent=msg('Select and copy the link below.','아래 링크를 선택해 복사하세요.');
    }
  });
  return {
    show(c,updateAddress){
      if(!window.location||!copy)return;
      exact=caseURL(window.location.href,c);
      language.href=caseURL(new URL(lang==='ko'?'lab-en.html':'lab-ko.html',window.location.href),c).href;
      status.textContent='';manual.hidden=true;
      if(updateAddress){
        const next=new URL(exact);next.hash=window.location.hash;
        if(next.href!==window.location.href)window.history.replaceState(window.history.state,'',next);
      }
    },
    invalid(){
      if(status)status.textContent=msg('Unknown case link. Showing the normal reference.','저장된 사례와 일치하지 않아 정상 기준 사례를 표시합니다.');
    }
  };
}
