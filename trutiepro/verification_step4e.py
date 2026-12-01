"""Scoped whole-response verification. Uses an externally declared assessment plan, never reference labels."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from .claim_validation import load_json, make_validator, response_errors
from .evidence_registry import require, valid_id
from .verification_step4b import result_for, unresolved, finish, complete, rows_for, ids, reference_scope_conflict
from .verification_step4c import group_context, special
from .verification_step4d import Step4DRegistry, check_claim as check_4d

VERSION = 'step4e-1'
FAMILIES = {'IDENTITY_AMOUNT','REFERENCE','CUTOFF','ACCOUNT','FX','SETTLEMENT','TRANSFORMATION',
            'ETL_CAUSE','TRANSFORMATION_CAUSE','SNAPSHOT','MATCHING','FULL_MATCH'}
GAPS = {'ACCOUNT':'ACCOUNT_MAPPING_MISSING','FX':'FX_RATE_MISSING','TRANSFORMATION':'TRANSFORMATION_RULE_MISSING',
        'ETL_CAUSE':'ETL_LINK_MISSING','SNAPSHOT':'SNAPSHOT_INCOMPLETE','MATCHING':'MATCH_AMBIGUOUS'}


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')).hexdigest()


def check_no_discrepancy(reg,claim):
    result=result_for(claim)
    errors=reg.reference_errors(claim)
    if errors:
        result['citation_errors']=errors
        return unresolved(result,'Unknown evidence reference')
    ctx,reason=group_context(reg,claim)
    if reason: return unresolved(result,reason)
    g,s,t,p=ctx
    if len(s)!=1 or len(t)!=1:
        return unresolved(result,'Full match limited to one-to-one identity scope')
    a,b=s[0],t[0]
    if a['reference']!=b['reference'] or reference_scope_conflict(reg,a['reference']):
        return unresolved(result,'Unique same-reference match required')
    if p['amount_rule']!='IDENTITY' or any(special(reg,g)) or any(r['group_id']==g['id'] for r in reg.transformation_rules) or a['currency']!=b['currency']:
        return unresolved(result,'Full match requires unambiguous same-currency identity rules')
    rules=[r for r in reg.reference_rules if r['reference']==a['reference']]
    mappings=[m for m in reg.account_mappings if m['source_account']==a['account'] and m['effective_from']<=a['date']<=m['effective_to']]
    if len(rules)!=1 or len(mappings)!=1 or rules[0]['expected_source_count']!=1 or rules[0]['expected_target_count']!=1:
        return unresolved(result,'Unique one-to-one count rule and effective account mapping required')
    events=[e for e in reg.operational_events if e['source_id']==a['id'] or e['target_id']==b['id']]
    if events:
        return unresolved(result,'Operational evidence outside narrow no-discrepancy contract')
    sr,tr=rows_for(reg,'source',a['reference']),rows_for(reg,'target',a['reference'])
    used=ids(sr)+ids(tr)+[p['id'],g['id'],rules[0]['id'],mappings[0]['id']]
    good=len(sr)==len(tr)==1 and b['date']>=a['date'] and a['amount_minor']==b['amount_minor'] and b['account']==mappings[0]['target_account']
    return finish(result,claim,{'match_group_id':g['id']},used,good)


def check_claim(reg,claim):
    if claim['claim_type']=='NO_DISCREPANCY': return check_no_discrepancy(reg,claim)
    return check_4d(reg,claim)


def validate_plan(reg,plan):
    require(isinstance(plan,dict) and set(plan)=={'case_id','checks'},'Plan must contain case_id and checks only')
    require(plan['case_id']==reg.case['case_id'],'Plan case_id mismatch')
    require(isinstance(plan['checks'],list) and 0<len(plan['checks'])<=100,'Plan requires 1-100 checks')
    covered=set(); seen=set()
    for c in plan['checks']:
        require(isinstance(c,dict) and set(c)=={'family','source_ids','target_ids'},'Invalid plan check fields')
        require(isinstance(c['family'],str) and c['family'] in FAMILIES,'Unknown assessment family')
        for side in ('source','target'):
            seq=c[side+'_ids']
            require(isinstance(seq,list) and len(seq)<=100 and all(valid_id(i) for i in seq) and len(seq)==len(set(seq)),'Invalid scope IDs')
            require(all(reg.get(i,side) is not None for i in seq),'Unknown or wrong-side plan record')
            covered.update(seq)
        require(c['source_ids'] or c['target_ids'],'Empty scope')
        key=(c['family'],tuple(sorted(c['source_ids'])),tuple(sorted(c['target_ids'])))
        require(key not in seen,'Duplicate assessment scope'); seen.add(key)
    require(covered==set(ids(reg.case['source'])+ids(reg.case['target'])),'Plan must cover every supplied record (including cutoff rows)')


def base(scope,typ,**fields):
    return {'claim_id':'probe','claim_type':typ,'source_ids':scope['source_ids'],'target_ids':scope['target_ids'],**fields}


def candidate(reg,scope,typ,validator,**fields):
    """Obtain canonical typed facts using existing deterministic checks. Not independent reference scoring."""
    schema=next(b for b in validator.schema['properties']['claims']['items']['oneOf'] if b['properties']['claim_type']['const']==typ)
    c=base(scope,typ,**fields)
    for k in schema['required']:
        if k in c: continue
        prop=schema['properties'][k]
        c[k]=1 if prop.get('type')=='integer' else (prop['enum'][0] if 'enum' in prop else 'probe')
    checked=check_claim(reg,c)
    for k,v in (checked.get('computed') or {}).items():
        if k in c and k not in ('claim_id','claim_type','source_ids','target_ids'):
            c[k]=v
    if response_errors({'case_id':reg.case['case_id'],'claims':[c]},reg.case['case_id'],validator):
        return None,checked
    checked=check_claim(reg,c)
    return (c if checked['verdict']=='VERIFIED' else None),checked


def derive(reg,scope,validator):
    f=scope['family']; s=[reg.get(i,'source') for i in scope['source_ids']]; t=[reg.get(i,'target') for i in scope['target_ids']]
    groups=[g for g in reg.case['match_groups'] if set(g['source_ids'])==set(scope['source_ids']) and set(g['target_ids'])==set(scope['target_ids'])]
    gid=groups[0]['id'] if len(groups)==1 else 'probe'
    options=[]
    if f=='IDENTITY_AMOUNT': options=[('AMOUNT_MISMATCH',{}),('WITHIN_TOLERANCE',{}),('GROUP_MATCH',{'match_group_id':gid})]
    elif f=='FULL_MATCH': options=[('NO_DISCREPANCY',{'match_group_id':gid})]
    elif f=='REFERENCE':
        refs={r['reference'] for r in s+t}
        if len(refs)!=1: return [],'Reference scope requires one business reference'
        ref=next(iter(refs))
        if set(ids(rows_for(reg,'source',ref)))!=set(scope['source_ids']) or set(ids(rows_for(reg,'target',ref)))!=set(scope['target_ids']):
            return [],'Reference scope must contain all eligible same-reference rows'
        options=[(typ,{'reference':ref}) for typ in ('MISSING_TARGET','MISSING_SOURCE','DUPLICATE_TARGET')]
    elif f=='CUTOFF':
        options=[('AFTER_CUTOFF',{'source_date':s[0]['date'] if s else '2000-01-01','cutoff_date':reg.case['policy']['cutoff']})]
    elif f=='ACCOUNT': options=[('ACCOUNT_MISMATCH',{})]
    elif f=='FX': options=[('FX_EXPECTED_AMOUNT_MISMATCH',{})]
    elif f=='SETTLEMENT': options=[('PARTIAL_SETTLEMENT',{})]
    elif f=='TRANSFORMATION': options=[('TRANSFORMATION_MISMATCH',{})]
    elif f in ('ETL_CAUSE','TRANSFORMATION_CAUSE'):
        code='ETL_FAILURE' if f=='ETL_CAUSE' else 'TRANSFORMATION_ERROR'
        for e in reg.operational_events:
            if e['source_id'] in scope['source_ids']:
                options.append(('CAUSE_ASSERTION',{'cause_code':code,'event_id':e['id'],'rule_id':e['rule_id']}))
    if f in GAPS: options.append(('EVIDENCE_GAP',{'gap_type':GAPS[f],'missing_evidence_id':None}))
    found=[]; last=[]
    for typ,fields in options:
        c,r=candidate(reg,scope,typ,validator,**fields)
        if c and not (f=='IDENTITY_AMOUNT' and typ=='GROUP_MATCH' and c['delta_minor']!=0): found.append(c)
        elif f=='ACCOUNT' and typ=='ACCOUNT_MISMATCH' and r.get('computed') and r['computed']['expected_account']==r['computed']['target_account']:
            return [],None # applicable mapping checked; no material mismatch to report
        last.append(r['reason'])
    if len(found)==1: return found,None
    if len(found)>1: return [],'Conflicting verified alternatives for assessment family'
    return [],'No supported observation established: '+'; '.join(dict.fromkeys(last))


def key(c):
    return digest({k:sorted(v) if k in ('source_ids','target_ids') else v for k,v in c.items() if k not in ('claim_id','evidence_refs')})


def evaluate(case,response,plan,validator,prior=None):
    reg=Step4DRegistry(case); validate_plan(reg,plan)
    hashes={'case_sha256':digest(case),'response_sha256':digest(response),'plan_sha256':digest(plan),'schema_sha256':digest(validator.schema)}
    if prior is not None:
        require(isinstance(prior,dict) and prior.get('version')==VERSION and prior.get('case_id')==case['case_id'] and isinstance(prior.get('hashes'),dict) and all(prior['hashes'].get(k)==hashes[k] for k in ('response_sha256','plan_sha256','schema_sha256')),'Prior report must identify same case, response, plan, schema and evaluator version')
    errors=response_errors(response,case['case_id'],validator)
    report={'version':VERSION,'evaluated_at_utc':datetime.now(timezone.utc).isoformat(),'case_id':case['case_id'],'hashes':hashes,
            'prior_report_sha256':digest(prior) if prior is not None else None,'prior_case_sha256':prior['hashes'].get('case_sha256') if prior is not None else None,'structural_errors':errors,'checks':[],
            'completeness_evaluated':False,'required_observations':[],'missing_observations':[],'scope_blockers':[],
            'accepted':False,'reconciliation_resolved':False,'scope_note':'Acceptance is limited to the declared assessment plan; supplied evidence and plan authority are not authenticated.','canonical_verified_claims':[],'status':'INVALID_RESPONSE' if errors else 'REJECTED'}
    if errors: return report
    checks=report['checks']=[check_claim(reg,c) for c in response['claims']]
    for c,r in zip(response['claims'],checks):
        r['implementation_scope_limit']=(c['claim_type']=='CAUSE_ASSERTION' and c['cause_code'] not in ('ETL_FAILURE','TRANSFORMATION_ERROR')) or (c['claim_type']=='EVIDENCE_GAP' and (c['gap_type']=='OTHER' or c['missing_evidence_id'] is not None))
    required={}
    for i,scope in enumerate(plan['checks'],1):
        obs,reason=derive(reg,scope,validator)
        if reason: report['scope_blockers'].append({'check':i,'family':scope['family'],'reason':reason})
        for c in obs:
            c={**c,'claim_id':f'R{i}'}; required[key(c)]=c
    report['required_observations']=list(required.values())
    verified={key(c):c for c,r in zip(response['claims'],checks) if r['verdict']=='VERIFIED' and not r['citation_errors']}
    # Additional verified claims allowed only if they share exact declared record scope.
    scopes={(tuple(sorted(c['source_ids'])),tuple(sorted(c['target_ids']))) for c in plan['checks']}
    outside=[c['claim_id'] for c in response['claims'] if (tuple(sorted(c['source_ids'])),tuple(sorted(c['target_ids']))) not in scopes]
    report['out_of_scope_claim_ids']=outside
    report['missing_observations']=[c for k,c in required.items() if k not in verified]
    report['completeness_evaluated']=not report['scope_blockers'] and bool(required)
    report['accepted']=report['completeness_evaluated'] and not report['missing_observations'] and not outside and len(checks)>0 and all(r['verdict']=='VERIFIED' and not r['citation_errors'] for r in checks)
    report['has_verified_evidence_gap']=any(c['claim_type']=='EVIDENCE_GAP' for c in verified.values())
    if report['accepted']:
        report['status']='ACCEPTED_WITH_EVIDENCE_GAP' if report['has_verified_evidence_gap'] else 'ACCEPTED'
        report['canonical_verified_claims']=[{k:v for k,v in c.items() if k!='evidence_refs'} for c in verified.values()]
        # Acceptance confirms an explanation, not settlement or repair; resolved only for narrow full match.
        report['reconciliation_resolved']=all(c['claim_type']=='NO_DISCREPANCY' for c in verified.values())
    elif report['scope_blockers'] or not required: report['status']='SCOPE_UNRESOLVED'
    elif outside or any(r['verdict']!='VERIFIED' or r['citation_errors'] for r in checks): report['status']='REJECTED'
    else: report['status']='INCOMPLETE'
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for a in ('case','response','plan'): p.add_argument('--'+a,required=True)
    p.add_argument('--schema',default='benchmarks/protocol/CLAIM_SCHEMA.json'); p.add_argument('--out'); p.add_argument('--prior-report')
    a=p.parse_args()
    try:
        report=evaluate(load_json(a.case),load_json(a.response),load_json(a.plan),make_validator(a.schema),load_json(a.prior_report) if a.prior_report else None)
        rendered=json.dumps(report,indent=2,ensure_ascii=False)+'\n'
        if a.out:
            dest=Path(a.out); dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('x',encoding='utf-8',newline='\n') as f: f.write(rendered)
        print(rendered,end='')
    except (ValueError,OSError) as exc: p.exit(2,f'Input/JSON error: {exc}\n')
    return 1 if report['status']=='INVALID_RESPONSE' else 0

if __name__=='__main__': raise SystemExit(main())
