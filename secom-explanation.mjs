const labels={both_caught:'Caught by both',gained:'Newly caught',lost:'No longer caught',neither_caught:'Missed by both'};
try {
  const response=await fetch('secom-explanation.json');
  if(!response.ok) throw Error('load');
  const data=await response.json();
  const budget=document.getElementById('audit-budget');
  const fold=document.getElementById('audit-fold');
  function render(){
    const b=Number(budget.value),f=fold.value==='all'?'all':Number(fold.value);
    const group=data.comparisons.find(r=>r.budget===b && r.fold===f);
    document.getElementById('queue-context').textContent=`${group.reviewed}/${group.entities} entities reviewed by each model. Baseline catches ${group.baseline_caught}/${group.failures} failures; top-20 catches ${group.candidate_caught}/${group.failures}. Passing entities reviewed: ${group.baseline_passes_reviewed} vs ${group.candidate_passes_reviewed}.`;
    document.getElementById('queue-counts').innerHTML=Object.entries(labels).map(([key,label])=>`<article class="${key}"><span>${label}</span><strong>${group[key]}</strong><small>Failures at this review budget</small></article>`).join('');
    const rows=data.failures.filter(r=>r.budget===b && (f==='all'||r.fold===f));
    document.getElementById('failure-ranks').innerHTML=rows.map(r=>`<tr class="${r.outcome}"><td>${r.fold}</td><th scope="row">${r.source_row}</th><td>${r.timestamp.slice(0,10)}</td><td>${r.baseline_rank}</td><td>${r.candidate_rank}</td><td>${r.review_cutoff}</td><td>${labels[r.outcome]}</td></tr>`).join('');
  }
  budget.addEventListener('change',render);fold.addEventListener('change',render);render();
  document.getElementById('feature-counts').textContent=`${data.features.shared_columns.length} of the 20 features recur in all three folds. Across the three selections, ${data.features.union_count} distinct columns appear.`;
  document.getElementById('shared-features').textContent=data.features.shared_columns.join(', ');
  document.getElementById('feature-presence').innerHTML=data.features.rows.map(r=>`<tr><th scope="row">${r.column}</th>${[1,2,3].map(f=>`<td class="${r.folds.includes(f)?'present':'absent'}">${r.folds.includes(f)?'Selected':'Not selected'}</td>`).join('')}<td>${r.count}/3</td></tr>`).join('');
  document.getElementById('ap-context').innerHTML=data.ap_context.map(r=>`<tr><th scope="row">${r.excluded_fold===null?'All folds':`Without fold ${r.excluded_fold}`}</th><td>${r.baseline_mean_ap.toFixed(4)}</td><td>${r.candidate_mean_ap.toFixed(4)}</td><td>+${r.difference.toFixed(4)}</td></tr>`).join('');
} catch(error){document.getElementById('audit-error').textContent='The explanation data could not load. Download the development package to inspect the saved audit.';}
