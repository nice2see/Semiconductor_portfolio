const names={isolation_forest:'Isolation Forest','logistic_C0.1':'Logistic regression C=0.1',logistic_C1:'Logistic regression C=1',missingness_logistic:'Missingness-only logistic',random_forest:'Random Forest'};
const pct=x=>(100*x).toFixed(2)+'%';
try{
 const response=await fetch('secom-data.json');if(!response.ok)throw new Error('Could not load saved results');const data=await response.json();
 const model=document.getElementById('model'),budget=document.getElementById('budget');
 function render(){const name=model.value,m=data.models[name],b=m.budgets.find(x=>x.budget===Number(budget.value));
 document.getElementById('selection-note').textContent=name===data.selected?'Validation-selected model. Not adopted after final evaluation.':'Prespecified comparison candidate. Not promoted based on test performance.';
 document.getElementById('metrics').innerHTML=[['Failures caught',`${b.caught} / ${m.fails}`,`${pct(b.recall)} recall`],['Failures missed',`${b.missed}`,`of ${m.fails} test failures`],['Entities reviewed',`${b.reviewed} / ${m.n}`,`${pct(b.review_fraction)} of the batch`]].map(([a,v,n])=>`<article><span>${a}</span><strong>${v}</strong><small>${n}</small></article>`).join('');
 document.getElementById('burden').textContent=`${b.reviewed_passes} passing entities are sent for review alongside ${b.caught} failures. Review precision: ${pct(b.precision)}. ${b.boundary_ties} entities share the boundary score.`;
 document.getElementById('random').textContent=`A uniformly random queue of the same size would catch ${b.random_expected_caught.toFixed(2)} failures on average. This is an expectation, not a measured competing model.`;
 document.getElementById('threshold').textContent=`${m.threshold_caught} failures caught; ${m.threshold_missed} missed; ${m.threshold_false_alarms} passing entities flagged. FPR ${pct(m.threshold_fpr)}, failure recall ${pct(m.threshold_recall)}.`;
 document.getElementById('comparison').innerHTML=Object.keys(names).map(n=>{const r=data.models[n];return `<tr ${n===name?'class="selected"':''}><th scope="row">${names[n]}${n===data.selected?' (selected)':''}</th><td>${data.validation_results[n].average_precision.toFixed(4)}</td><td>${r.average_precision.toFixed(4)}</td><td>${r.roc_auc.toFixed(4)}</td><td>${pct(r.threshold_fpr)}</td><td>${pct(r.threshold_recall)}</td></tr>`;}).join('');
 document.getElementById('baseline').textContent=`Constant-score AP baseline: ${data.baseline_ap.toFixed(4)} on test (21/342 failures); ${(7/293).toFixed(4)} on validation. AP is average precision, not trapezoidal PR area.`;
 }model.addEventListener('change',render);budget.addEventListener('change',render);render();
}catch(e){document.getElementById('error').textContent='Saved results could not load. Please download the benchmark ZIP or retry.';}
