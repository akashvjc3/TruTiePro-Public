"""Preflight draft dataset compatibility; NOT an independent accuracy evaluation."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from .claim_validation import make_validator, load_json, parse_json
from .finexplainbench_dataset import COUNTS, render
from .verification_step4e import evaluate

PATHS=('model_inputs/cases.jsonl','model_inputs/assessment_plans.jsonl','restricted/reference_observations.jsonl','restricted/scenario_index.jsonl')


def load_dataset(root):
    root=Path(root); manifest=load_json(root/'manifest.json')
    if manifest['case_count']!=1000 or manifest['scenario_counts']!=COUNTS or set(manifest['sha256'])!=set(PATHS):
        raise ValueError('Manifest does not match planned corpus')
    tables=[]
    for path in PATHS:
        data=(root/path).read_bytes()
        if hashlib.sha256(data).hexdigest()!=manifest['sha256'][path]: raise ValueError('Checksum mismatch: '+path)
        rows=[parse_json(line) for line in data.decode('utf-8').splitlines()]
        table={r['case_id']:r for r in rows}
        if len(rows)!=1000 or len(table)!=len(rows): raise ValueError('Missing or duplicate case IDs: '+path)
        tables.append(table)
    if any(set(t)!=set(tables[0]) for t in tables): raise ValueError('Case IDs do not align')
    if Counter(r['primary_scenario'] for r in tables[3].values())!=COUNTS: raise ValueError('Scenario distribution differs')
    return tables


def audit(root,schema='benchmarks/protocol/CLAIM_SCHEMA.json'):
    cases,plans,refs,index=load_dataset(root); validator=make_validator(schema)
    outcomes=Counter(); types=Counter(); tags=Counter(); issues=[]; mutation_blocked=0; omissions=0; omission_blocked=0
    fingerprints=set()
    for cid,case in cases.items():
        fp=render({k:v for k,v in case.items() if k!='case_id'})
        if fp in fingerprints: issues.append({'case_id':cid,'issue':'Duplicate evidence content'})
        fingerprints.add(fp)
        if set(case)&{'primary_scenario','secondary_tags','claims','ground_truth','reference_status','rationales'}: issues.append({'case_id':cid,'issue':'Label leak in case'})
        ref=refs[cid]; plan=plans[cid]; tags.update(index[cid]['secondary_tags']); types.update(c['claim_type'] for c in ref['claims'])
        try:
            report=evaluate(case,ref,plan,validator); outcomes[report['status']]+=1
            if not report['accepted']: issues.append({'case_id':cid,'issue':'Construction reference not accepted','status':report['status'],'scope_blockers':report['scope_blockers'],'checks':report['checks']})
            # Deliberately fabricated citation. A software compatibility smoke test only.
            wrong=deepcopy(ref); wrong['claims'][0]['evidence_refs'].append('FABRICATED-TEST-ID')
            if not evaluate(case,wrong,plan,validator)['accepted']: mutation_blocked+=1
            else: issues.append({'case_id':cid,'issue':'Fabricated citation accepted'})
            if len(ref['claims'])>1:
                omissions+=1; omitted=deepcopy(ref); omitted['claims'].pop()
                if not evaluate(case,omitted,plan,validator)['accepted']: omission_blocked+=1
                else: issues.append({'case_id':cid,'issue':'Required construction observation omitted but accepted'})
        except Exception as exc:
            issues.append({'case_id':cid,'issue':f'{type(exc).__name__}: {exc}'})
    return {'status':'PASS' if not issues else 'FAIL','purpose':'DRAFT_COMPATIBILITY_ONLY_NOT_AI_ACCURACY','cases':len(cases),'distinct_evidence_payloads':len(fingerprints),'scenario_counts':dict(Counter(r['primary_scenario'] for r in index.values())),'reference_claim_counts':dict(types),'secondary_tag_counts':dict(tags),'construction_reference_status_counts':dict(outcomes),'fabricated_citation_tests':len(cases),'fabricated_citation_blocked':mutation_blocked,'omission_tests':omissions,'omission_blocked':omission_blocked,'independent_review_complete':False,'issues':issues}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--dataset',required=True); p.add_argument('--out'); a=p.parse_args()
    result=audit(a.dataset); text=json.dumps(result,indent=2,sort_keys=True)+'\n'
    if a.out:
        out=Path(a.out); out.parent.mkdir(parents=True,exist_ok=True)
        with out.open('x',encoding='utf-8',newline='\n') as f: f.write(text)
    print(text,end=''); return 0 if result['status']=='PASS' else 1

if __name__=='__main__': raise SystemExit(main())
