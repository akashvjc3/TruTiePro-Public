"""Generate the draft FinExplainBench corpus. No verifier or model calls.
Construction-time reference observations are provisional, not independent human labels.
"""
import argparse
import csv
import hashlib
import json
import random
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, ROUND_HALF_EVEN
from pathlib import Path

SEED = 20261201
VERSION = 'finexplainbench-draft-v1'
COUNTS = dict(zip(('MISSING_TARGET','MISSING_SOURCE','DUPLICATE_TARGET','AMOUNT','GL_MAPPING','FX','CUTOFF','TOLERANCE','PARTIAL','ONE_TO_MANY','MANY_TO_MANY','ETL','TRANSFORM','MULTI','MATCHED'), (80,60,70,100,80,70,70,60,60,60,50,60,60,60,60)))


def render(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def make_case(scenario, index, rng, cid):
    # All values are invented. Dates represent accounting scope, not execution history.
    ref = 'TX-' + format(rng.getrandbits(48), '012x')
    currency = rng.choice(['USD','EUR'])
    day = rng.randint(1,26)
    date = f'2026-01-{day:02d}'
    target_date = f'2026-01-{day+rng.randint(0,3):02d}'
    a = rng.randint(10000, 20000000)
    if scenario not in ('PARTIAL','ONE_TO_MANY','MANY_TO_MANY') and index % 7 == 0:
        a = -a
    acc = str(rng.randrange(100000,199999)); mapped = str(rng.randrange(200000,299999))
    wrongacc = str(rng.randrange(300000,399999))
    tol = rng.choice([0,1,5,25,100]); delta = rng.choice([-1,1]) * (tol+rng.randint(1, min(abs(a)//3, 100000)))
    case = {'case_id':cid,'source':[],'target':[], 'policy':{'id':'P1','cutoff':'2026-01-31','source_complete':True,'target_complete':True,'tolerance_minor':tol,'amount_rule':'IDENTITY'},'match_groups':[]}
    plan = {'case_id':cid,'checks':[]}; claims=[]; tags=[]; rationale=[]

    def row(side, amount, cur=currency, dt=None, account=None, reference=ref):
        r={'id':('S' if side=='source' else 'T')+str(len(case[side])+1),'reference':reference,'amount_minor':amount,'currency':cur,'date':dt or (date if side=='source' else target_date),'account':account or (acc if side=='source' else mapped)}
        case[side].append(r); return r['id']
    def members():
        return [r['id'] for r in case['source']], [r['id'] for r in case['target']]
    def group():
        s,t=members(); case['match_groups']=[{'id':'G1','source_ids':s,'target_ids':t}]
    def rule(ns=1,nt=1):
        case['reference_rules']=[{'id':'R1','reference':ref,'expected_source_count':ns,'expected_target_count':nt}]
    def mapping():
        case['account_mappings']=[{'id':'M1','source_account':acc,'target_account':mapped,'effective_from':'2026-01-01','effective_to':'2026-01-31'}]
    def scope(f):
        s,t=members(); plan['checks'].append({'family':f,'source_ids':s,'target_ids':t})
    def claim(typ, why, refs=(), **kwargs):
        s,t=members(); claims.append({'claim_id':f'C{len(claims)+1}','claim_type':typ,'source_ids':s,'target_ids':t,'evidence_refs':s+t+['P1']+list(refs),**kwargs}); rationale.append(why)
    def gap(code,why,refs=()):
        tags.append(code); claim('EVIDENCE_GAP',why,refs,gap_type=code,missing_evidence_id=None)
    def money(typ, why, expected, actual, refs=('G1',), cur=currency, **fields):
        claim(typ,why,refs,currency=cur,source_amount_minor=sum(r['amount_minor'] for r in case['source']),target_amount_minor=actual,expected_target_minor=expected,delta_minor=actual-expected,tolerance_minor=case['policy']['tolerance_minor'],**fields)
    def pair(target, target_account=mapped):
        row('source',a); row('target',target,account=target_account); group()
    def etl_event():
        case['operational_events']=[{'id':'E1','source_id':'S1','target_id':None,'event_date':date,'outcome':'LOAD_FAILED_FINAL','rule_id':None,'applied_offset_minor':None}]

    if scenario in ('MISSING_TARGET','MISSING_SOURCE','DUPLICATE_TARGET','CUTOFF','ETL'):
        if scenario!='MISSING_SOURCE': row('source',a,dt=f'2026-02-{rng.randint(1,20):02d}' if scenario=='CUTOFF' else date)
        if scenario in ('MISSING_SOURCE','DUPLICATE_TARGET'): row('target',a)
        if scenario=='DUPLICATE_TARGET':
            for _ in range(1+(index%3==0)): row('target',a)
        if scenario=='CUTOFF' and index%2: row('target',a,dt='2026-02-25')
        rule()
        if scenario in ('MISSING_TARGET','MISSING_SOURCE') and index%8==0:
            case['policy']['target_complete' if scenario=='MISSING_TARGET' else 'source_complete']=rng.choice([False,None]); scope('SNAPSHOT'); gap('SNAPSHOT_INCOMPLETE','Absent counterpart cannot establish absence in an incomplete or unknown snapshot.')
        elif scenario=='CUTOFF':
            scope('CUTOFF'); claim('AFTER_CUTOFF','Source date exceeds inclusive cutoff; no in-scope target.',('R1',),source_date=case['source'][0]['date'],cutoff_date='2026-01-31')
        elif scenario=='DUPLICATE_TARGET':
            scope('REFERENCE'); claim('DUPLICATE_TARGET','Distinct eligible target rows exceed the declared one-target multiplicity.',('R1',),reference=ref,observed_count=len(case['target']),expected_count=1)
        else:
            scope('REFERENCE'); typ='MISSING_SOURCE' if scenario=='MISSING_SOURCE' else 'MISSING_TARGET'; claim(typ,'Complete eligible snapshot lacks the expected counterpart.',('R1',),reference=ref)
            if scenario=='ETL':
                etl_event(); scope('ETL_CAUSE'); claim('CAUSE_ASSERTION','Transaction-linked terminal failure supports missing-target explanation.',('R1','E1'),cause_code='ETL_FAILURE',event_id='E1',rule_id=None)
            elif scenario=='MISSING_TARGET' and index%5==0:
                scope('ETL_CAUSE'); gap('ETL_LINK_MISSING','Missing target is observable but no qualifying linked event was supplied.',('R1',))
    elif scenario in ('AMOUNT','TOLERANCE','GL_MAPPING','MULTI','MATCHED'):
        if scenario=='TOLERANCE':
            tol=rng.randint(1,100); case['policy']['tolerance_minor']=tol
            delta=rng.choice([-1,1])*(tol if index%3==0 else (rng.randint(1,tol) if index%3==1 else tol+rng.randint(1,100)))
        if scenario in ('GL_MAPPING','MATCHED'): delta=0
        pair(a+delta,wrongacc if scenario in ('GL_MAPPING','MULTI') else mapped); rule()
        if not (scenario=='GL_MAPPING' and index%5==0): mapping()
        if scenario=='MATCHED':
            scope('FULL_MATCH'); claim('NO_DISCREPANCY','Exact same-currency amount, authorized membership, count, effective mapping and chronological in-scope dates agree.',('G1','R1','M1'),match_group_id='G1')
        else:
            if scenario!='GL_MAPPING':
                scope('IDENTITY_AMOUNT'); typ='WITHIN_TOLERANCE' if abs(delta)<=tol else 'AMOUNT_MISMATCH'; money(typ,'Signed target-minus-expected difference compared with tolerance.',a,a+delta)
            # The account dimension is assessed for all these one-to-one identity cases.
            scope('ACCOUNT')
            if scenario=='GL_MAPPING' and index%5==0: gap('ACCOUNT_MAPPING_MISSING','No applicable account mapping was supplied.',('G1',))
            elif scenario in ('GL_MAPPING','MULTI'): claim('ACCOUNT_MISMATCH','Actual target account differs from unique effective mapping.',('G1','M1'),expected_account=mapped,target_account=wrongacc)
            if scenario=='GL_MAPPING':
                scope('IDENTITY_AMOUNT'); money('GROUP_MATCH','Monetary totals agree; this does not establish account correctness.',a,a,match_group_id='G1')
    elif scenario=='FX':
        other='EUR' if currency=='USD' else 'USD'; num,den=rng.choice([(9,10),(11,10),(7,8),(5,4),(3,2),(1,2)])
        rounding=rng.choice(['HALF_UP','HALF_EVEN']); expected=int((Decimal(a)*Decimal(num)/Decimal(den)).quantize(Decimal(1),rounding=ROUND_HALF_UP if rounding=='HALF_UP' else ROUND_HALF_EVEN)); b=expected+delta
        row('source',a); row('target',b,cur=other); group(); case['policy']['amount_rule']=None
        case['fx_policies']=[{'id':'FP1','group_id':'G1','rate_date_basis':'SOURCE_DATE','rounding':rounding}]
        scope('FX')
        if index%5==0: case['fx_rates']=[]; gap('FX_RATE_MISSING','Applicable directed rate unavailable; expected amount not established.',('G1','FP1'))
        else:
            case['fx_rates']=[{'id':'FX1','source_currency':currency,'target_currency':other,'effective_from':'2026-01-01','effective_to':'2026-01-31','rate_numerator':num,'rate_denominator':den}]
            money('FX_EXPECTED_AMOUNT_MISMATCH','Decimal rational conversion rounded per policy; discrepancy exceeds tolerance.',expected,b,('G1','FP1','FX1'),cur=other,source_currency=currency,target_currency=other,rate_numerator=num,rate_denominator=den)
    elif scenario=='PARTIAL':
        b=rng.randint(a//4,a*3//4); first=rng.randint(1,b-1); row('source',a); row('target',first); row('target',b-first); group()
        case['settlement_terms']=[{'id':'ST1','group_id':'G1','basis':'SOURCE_INVOICE_TARGET_PAYMENTS','partial_allowed':True}]; scope('SETTLEMENT'); claim('PARTIAL_SETTLEMENT','Documented partial payments leave positive outstanding invoice balance above tolerance.',('G1','ST1'),currency=currency,expected_target_minor=a,target_amount_minor=b,outstanding_minor=a-b)
    elif scenario in ('ONE_TO_MANY','MANY_TO_MANY'):
        if scenario=='MANY_TO_MANY': first=rng.randint(1,a-1); row('source',first); row('source',a-first)
        else: row('source',a)
        b=a+(delta if index%3==1 else 0); first=rng.randint(1,b-1); row('target',first); row('target',b-first); group()
        if index%10==0:
            s,t=members(); case['match_groups'].append({'id':'G2','source_ids':s[:1],'target_ids':t[:1]}); scope('MATCHING'); gap('MATCH_AMBIGUOUS','Authorized groups overlap, so unique membership cannot be established.',('G1','G2'))
        else:
            scope('IDENTITY_AMOUNT'); typ='GROUP_MATCH' if a==b else 'AMOUNT_MISMATCH'; money(typ,'Compare aggregates of the unique authorized group.',a,b,**({'match_group_id':'G1'} if typ=='GROUP_MATCH' else {}))
    elif scenario=='TRANSFORM':
        offset=rng.randint(-10000,10000); expected=a+offset; b=expected+delta; pair(b); case['policy']['amount_rule']=None
        case['transformation_rules']=[{'id':'TR1','group_id':'G1','operation':'ADD_FIXED_MINOR','offset_minor':offset,'effective_from':'2026-01-01','effective_to':'2026-01-31'}]
        scope('TRANSFORMATION'); money('TRANSFORMATION_MISMATCH','Expected target is source plus authorized fixed offset; observed delta exceeds tolerance.',expected,b,('G1','TR1'),rule_id='TR1')
        if index%2==0:
            case['operational_events']=[{'id':'E1','source_id':'S1','target_id':'T1','event_date':date,'outcome':'TRANSFORM_APPLIED','rule_id':'TR1','applied_offset_minor':offset+delta}]; scope('TRANSFORMATION_CAUSE'); claim('CAUSE_ASSERTION','Linked trace reproduces actual target amount using incorrect offset.',('G1','TR1','E1'),cause_code='TRANSFORMATION_ERROR',event_id='E1',rule_id='TR1')
    else: raise ValueError(scenario)
    # Shuffle record/evidence order without changing identities or membership.
    for side in ('source','target'): rng.shuffle(case[side])
    rng.shuffle(plan['checks'])
    if a<0: tags.append('NEGATIVE_SOURCE_AMOUNT')
    return case,plan,{'case_id':cid,'claims':claims}, {'case_id':cid,'primary_scenario':scenario,'secondary_tags':tags,'rationales':rationale,'reference_status':'CONSTRUCTION_DRAFT_NOT_INDEPENDENTLY_REVIEWED'}


def generate(seed=SEED):
    rng=random.Random(seed)
    schedule=[(s,i) for s,n in COUNTS.items() for i in range(n)]; rng.shuffle(schedule)
    return [make_case(s,i,rng,'FEB-'+format(rng.getrandbits(64),'016x')) for s,i in schedule]


def write_dataset(out, seed=SEED, matrix='benchmarks/protocol/SCENARIO_MATRIX.csv'):
    with open(matrix,encoding='utf-8-sig',newline='') as f:
        declared={r['scenario_id']:int(r['planned_case_count']) for r in csv.DictReader(f)}
    if declared!=COUNTS: raise ValueError('Scenario matrix differs from generator; review protocol before generating')
    rows=generate(seed); out=Path(out); out.mkdir(parents=True,exist_ok=False)
    paths=['model_inputs/cases.jsonl','model_inputs/assessment_plans.jsonl','restricted/reference_observations.jsonl','restricted/scenario_index.jsonl']
    hashes={}
    for i,rel in enumerate(paths):
        p=out/rel; p.parent.mkdir(parents=True,exist_ok=True); data=('\n'.join(render(row[i]) for row in rows)+'\n').encode('utf-8'); p.write_bytes(data); hashes[rel]=hashlib.sha256(data).hexdigest()
    manifest={'version':VERSION,'status':'DRAFT_NOT_FROZEN','created_at_utc':datetime.now(timezone.utc).isoformat(),'seed':seed,'accounting_cutoff':'2026-01-31','case_count':len(rows),'scenario_counts':COUNTS,'synthetic':True,'independent_review_complete':False,'sha256':hashes,'generator_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'scenario_matrix_sha256':hashlib.sha256(Path(matrix).read_bytes()).hexdigest()}
    (out/'manifest.json').write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode('utf-8'))
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--out',required=True); p.add_argument('--seed',type=int,default=SEED); a=p.parse_args(); print(json.dumps(write_dataset(a.out,a.seed),indent=2))

if __name__=='__main__': main()
