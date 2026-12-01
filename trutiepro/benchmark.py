"""Score predictions independently of acceptance. Exact reason-code set is the target."""
import argparse,json
from collections import Counter
from pathlib import Path
from .generate import load,dump
from .core import verify

def evaluate(cases,truth,predictions):
    byid={r['case_id']:r for r in cases}; gt={r['case_id']:set(r['expected_claims']) for r in truth}
    stats=Counter(); statuses=Counter(); kinds=Counter(); rows=[]; seen=set(); case_ids=set()
    for row in predictions:
        cid=row['case_id']; pid=row.get('candidate_id',cid)
        if pid in seen: raise ValueError(f'Duplicate prediction identifier {pid}')
        seen.add(pid); case_ids.add(cid)
        claims=row.get('claims'); result=verify(byid[cid],claims)
        valid=isinstance(claims,list) and all(isinstance(c,str) for c in claims) and len(set(claims))==len(claims)
        correct=valid and set(claims)==gt[cid]
        accepted=result['status']=='accepted'; stats['total']+=1; stats['baseline_exact']+=correct; stats['accepted']+=accepted
        stats['accepted_correct']+=accepted and correct; stats['accepted_incorrect']+=accepted and not correct
        stats['rejected_correct']+=not accepted and correct; stats['rejected_incorrect']+=not accepted and not correct
        stats['rules_ground_truth_exact']+=set(result['verified_claims'])==gt[cid]
        stats['accepted_data_gap']+=accepted and bool(result.get('data_gap'))
        statuses[result['status']]+=1
        claim_states={x['status'] for x in result['checks']}
        stats['has_inaccurate_or_unverifiable_claim']+=bool(claim_states & {'inaccurate','unverifiable'})
        if 'kind' in row: kinds[row['kind']]+=1
        rows.append({'case_id':cid,'candidate_id':pid,'claims':claims,'ground_truth':sorted(gt[cid]),'baseline_exact':correct,**result})
    n=stats['total']; accepted=stats['accepted']; wrong=n-stats['baseline_exact']
    def pct(a,b): return round(a*100/b,4) if b else None
    metrics={**{k:stats[k] for k in ('total','baseline_exact','accepted','accepted_correct','accepted_incorrect','rejected_correct','rejected_incorrect','rules_ground_truth_exact','accepted_data_gap')},
      'has_inaccurate_or_unverifiable_claim':stats['has_inaccurate_or_unverifiable_claim'],
      'has_inaccurate_or_unverifiable_claim_pct':pct(stats['has_inaccurate_or_unverifiable_claim'],n),
      'distinct_cases':len(case_ids),'dataset_cases':len(cases),'baseline_not_exact':wrong,
      'baseline_exact_pct':pct(stats['baseline_exact'],n),'baseline_not_exact_pct':pct(wrong,n),
      'accepted_precision_pct':pct(stats['accepted_correct'],accepted),'acceptance_coverage_pct':pct(accepted,n),
      'incorrect_rejection_pct':pct(stats['rejected_incorrect'],wrong),'correct_retention_pct':pct(stats['accepted_correct'],stats['baseline_exact']),
      'rules_ground_truth_exact_pct':pct(stats['rules_ground_truth_exact'],n),'status_counts':dict(statuses),'candidate_kind_counts':dict(kinds)}
    return metrics,rows

def main():
    p=argparse.ArgumentParser(); p.add_argument('--cases',default='data/cases.jsonl'); p.add_argument('--truth',default='data/ground_truth.jsonl'); p.add_argument('--predictions',required=True); p.add_argument('--out',required=True); a=p.parse_args()
    metrics,rows=evaluate(load(a.cases),load(a.truth),load(a.predictions)); out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    (out/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n',encoding='utf-8'); dump(out/'checks.jsonl',rows); print(json.dumps(metrics,indent=2))
if __name__=='__main__': main()
