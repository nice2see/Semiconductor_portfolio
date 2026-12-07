// Join by variant, noise and case identity; scenarios recur across physical variants.
import evidence from './drift-replay-data.mjs';
const key=(seed,caseID,condition)=>JSON.stringify([seed,caseID,condition]);
const rankByCase=new Map(evidence.rows.map(([seed,id,c,n])=>[key(seed,id,c),n]));
export function lineRatioDecision(c){
  if(c.variant!==evidence.variant || c.parent!==evidence.parent)return null;
  const entry=Object.entries(evidence.conditions).find(([,v])=>v[0]===c.structure && v[1]===c.rho && v[2]===c.sigma);
  if(!entry)return null;
  const condition=entry[0], tailNumerator=rankByCase.get(key(c.seed,c.scenario,condition));
  if(tailNumerator===undefined)throw new Error('Missing paired line-ratio prediction.');
  const metrics=evidence.rates[condition], regime={mild_unseen:'mild',strong_unseen:'strong'}[c.regime];
  const recall=c.family==='nominal'?null:metrics[regime+'_'+c.family];
  if(c.family!=='nominal' && !recall)throw new Error('Missing paired line-ratio recall.');
  const tail=tailNumerator/evidence.denominator;
  return {model:evidence.model,condition,tail,tail_n:tailNumerator,denominator:evidence.denominator,alarm:tail<=.05,
    falseAlarm:metrics.false_alarm,recall};
}
