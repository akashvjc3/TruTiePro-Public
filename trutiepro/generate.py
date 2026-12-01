"""Seeded synthetic fixtures. Expected labels are assigned by fixture construction, not by verifier."""
import json, random
from pathlib import Path
from .core import LABELS

SCENARIOS={
 'match':['NO_DISCREPANCY'], 'fx_match':['NO_DISCREPANCY'],
 'missing_target':['MISSING_TARGET'],'missing_source':['MISSING_SOURCE'],
 'cutoff':['AFTER_CUTOFF'],'duplicate':['DUPLICATE_TARGET'],
 'mapping':['ACCOUNT_MISMATCH'],'amount':['AMOUNT_MISMATCH'],
 'tolerance':['WITHIN_TOLERANCE'],'fx_difference':['FX_EXPECTED_AMOUNT_MISMATCH'],
 'fx_unknown':['FX_RATE_UNAVAILABLE'],'multi':['ACCOUNT_MISMATCH','AMOUNT_MISMATCH'],
 'multi_fx_unknown':['ACCOUNT_MISMATCH','FX_RATE_UNAVAILABLE'],
 'multi_duplicate':['ACCOUNT_MISMATCH','DUPLICATE_TARGET'],
}
SEED=20261124

def dump(path,rows):
    Path(path).write_text(''.join(json.dumps(x,sort_keys=True)+'\n' for x in rows),encoding='utf-8')

def load(path):
    return [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines() if x.strip()]

def generate(n=1000,seed=SEED):
    rng=random.Random(seed)
    names=list(SCENARIOS)
    schedule=(names*(n//len(names)))+names[:n%len(names)]
    rng.shuffle(schedule)
    cases,truth=[],[]
    for i,kind in enumerate(schedule,1):
        ref=f'R{i:04d}'
        amt=rng.randint(100,500000)*2*rng.choice([1,1,1,-1])
        a=rng.choice(['1000','2000','3000']); mapped={'1000':'4100','2000':'5200','3000':'6300'}
        other=rng.choice([x for x in mapped.values() if x!=mapped[a]])
        tolerance=rng.randint(1,5); delta=rng.choice([-1,1])*rng.randint(tolerance+1,tolerance+10000)
        s={'ref':ref,'amount_minor':amt,'currency':'USD','account':a,'date':f'2026-01-{rng.randint(1,30):02d}'}
        t={**s,'account':mapped[a]}
        p={'cutoff':'2026-01-31','tolerance_minor':tolerance,'account_map':mapped,'fx_rates':{'EUR/USD':[3,2]}}
        if kind=='cutoff': s['date']='2026-02-01'
        if kind in ('mapping','multi','multi_fx_unknown','multi_duplicate'): t['account']=other
        if kind in ('amount','multi'): t['amount_minor']+=delta
        if kind=='tolerance': t['amount_minor']+=rng.choice([-1,1])*rng.randint(1,tolerance)
        if kind in ('fx_match','fx_difference','fx_unknown','multi_fx_unknown'):
            s['currency']='EUR'; t['amount_minor']=amt*3//2
            if kind=='fx_difference': t['amount_minor']+=delta
            if kind in ('fx_unknown','multi_fx_unknown'): p['fx_rates']={}
        source=[] if kind=='missing_source' else [s]
        target=[] if kind in ('missing_target','cutoff') else [t,t.copy()] if kind in ('duplicate','multi_duplicate') else [t]
        cases.append({'case_id':f'C{i:04d}','reference':ref,'source':source,'target':target,'policy':p})
        truth.append({'case_id':f'C{i:04d}','scenario':kind,'expected_claims':sorted(SCENARIOS[kind])})
    return cases,truth

def stress(cases,truth):
    """Enumerate correct, omitted and single extra/replacement claims (not model outputs)."""
    for case,gt in zip(cases,truth,strict=True):
        labels=gt['expected_claims']; cid=case['case_id']
        yield {'case_id':cid,'candidate_id':cid+':correct','claims':labels,'kind':'correct'}
        for i,code in enumerate(labels):
            yield {'case_id':cid,'candidate_id':f'{cid}:omit:{code}','claims':[x for x in labels if x!=code],'kind':'omission'}
        for code in LABELS:
            if code not in labels:
                yield {'case_id':cid,'candidate_id':f'{cid}:extra:{code}','claims':labels+[code],'kind':'extra'}
                if len(labels)==1:
                    yield {'case_id':cid,'candidate_id':f'{cid}:replace:{code}','claims':[code],'kind':'replacement'}

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('--n',type=int,default=1000); ap.add_argument('--seed',type=int,default=SEED); ap.add_argument('--out',default='data'); args=ap.parse_args()
    out=Path(args.out); out.mkdir(parents=True,exist_ok=True)
    cases,truth=generate(args.n,args.seed); dump(out/'cases.jsonl',cases); dump(out/'ground_truth.jsonl',truth); dump(out/'stress_candidates.jsonl',stress(cases,truth))
