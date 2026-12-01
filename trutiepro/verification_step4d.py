"""Step 4D: bounded transformation, transaction-linked cause and evidence-gap checks."""
import argparse
import json
from .claim_validation import load_json, make_validator, response_errors
from .evidence_registry import require, valid_id, valid_date
from .verification_step4b import (result_for, unresolved, finish, complete, ids,
    relevant_groups, rows_for, check_reference)
from .verification_step4c import (Step4CRegistry, check_claim as check_4c,
    group_context, special)

TYPES_4D = frozenset({'CAUSE_ASSERTION','TRANSFORMATION_MISMATCH','EVIDENCE_GAP'})


class Step4DRegistry(Step4CRegistry):
    def __init__(self, case):
        require(isinstance(case,dict),'Case must be an object')
        extra={'transformation_rules','operational_events'}
        super().__init__({k:v for k,v in case.items() if k not in extra})
        self.transformation_rules=case.get('transformation_rules',[])
        self.operational_events=case.get('operational_events',[])
        for field in extra:
            require(isinstance(case.get(field,[]),list),f'{field} must be a list')
        for r in self.transformation_rules:
            require(isinstance(r,dict) and set(r)=={'id','group_id','operation','offset_minor','effective_from','effective_to'},'Invalid transformation rule fields')
            require(valid_id(r['group_id']) and self.get(r['group_id'],'group') is not None,'Unknown transformation group')
            require(r['operation']=='ADD_FIXED_MINOR' and type(r['offset_minor']) is int,'Unsupported transformation rule')
            require(valid_date(r['effective_from']) and valid_date(r['effective_to']) and r['effective_from']<=r['effective_to'],'Invalid transformation effective dates')
            self.add('transformation_rule',r)
        for e in self.operational_events:
            require(isinstance(e,dict) and set(e)=={'id','source_id','target_id','event_date','outcome','rule_id','applied_offset_minor'},'Invalid operational event fields')
            require(valid_id(e['source_id']) and self.get(e['source_id'],'source') is not None,'Unknown event source')
            require(valid_date(e['event_date']),'Invalid event date')
            require(e['outcome'] in ('LOAD_FAILED_FINAL','LOAD_SUCCEEDED','TRANSFORM_APPLIED'),'Unsupported event outcome')
            if e['outcome']=='TRANSFORM_APPLIED':
                require(valid_id(e['target_id']) and self.get(e['target_id'],'target') is not None,'Unknown event target')
                # A rule may be referenced but not supplied. This is a gap, not an invalid input.
                require(valid_id(e['rule_id']) and type(e['applied_offset_minor']) is int,'Invalid transformation trace')
            else:
                require(e['target_id'] is None and e['rule_id'] is None and e['applied_offset_minor'] is None,'Unexpected load event fields')
            self.add('operational_event',e)


def active_rules(reg,g,s):
    return [r for r in reg.transformation_rules if r['group_id']==g['id'] and r['effective_from']<=s['date']<=r['effective_to']]


def transform_context(reg,claim):
    ctx,reason=group_context(reg,claim)
    if reason: return None,reason
    g,s,t,p=ctx
    if len(s)!=1 or len(t)!=1 or s[0]['currency']!=t[0]['currency'] or t[0]['date']<s[0]['date']:
        return None,'Transformation requires same-currency, chronologically consistent one-to-one group'
    if p['amount_rule'] is not None or any(special(reg,g)):
        return None,'Conflicting identity, FX or settlement policy'
    return (g,s[0],t[0],p),None


def transform_values(g,s,t,p,r):
    a,b=s['amount_minor'],t['amount_minor']
    expected=a+r['offset_minor']
    return {'rule_id':r['id'],'currency':s['currency'],'source_amount_minor':a,
            'target_amount_minor':b,'expected_target_minor':expected,
            'delta_minor':b-expected,'tolerance_minor':p['tolerance_minor']}


def check_transform(reg,claim,result):
    ctx,reason=transform_context(reg,claim)
    if reason: return unresolved(result,reason)
    g,s,t,p=ctx
    rules=active_rules(reg,g,s)
    if len(rules)!=1: return unresolved(result,'Unique effective transformation rule required')
    r=rules[0]
    computed=transform_values(g,s,t,p,r)
    return finish(result,claim,computed,[s['id'],t['id'],p['id'],g['id'],r['id']],abs(computed['delta_minor'])>p['tolerance_minor'])


def missing_target_context(reg,claim):
    if len(claim['source_ids'])!=1 or claim['target_ids']:
        return None,'ETL missing-target scope requires one source and no target IDs'
    s=reg.get(claim['source_ids'][0],'source')
    if s is None: return None,'Unknown source'
    probe={'claim_id':'probe','claim_type':'MISSING_TARGET','reference':s['reference'],
           'source_ids':[s['id']],'target_ids':[]}
    checked=check_reference(reg,probe,result_for(probe))
    if checked['verdict']!='VERIFIED':
        return None,'Missing target must first be established in complete scoped snapshots'
    return (s,checked['evidence_used']),None


def load_events(reg,s):
    cutoff=reg.case['policy']['cutoff']
    return [e for e in reg.operational_events if e['source_id']==s['id'] and s['date']<=e['event_date']<=cutoff and e['outcome'] in ('LOAD_FAILED_FINAL','LOAD_SUCCEEDED')]


def check_cause(reg,claim,result):
    code=claim['cause_code']
    if code not in ('ETL_FAILURE','TRANSFORMATION_ERROR'):
        return unresolved(result,'Cause code outside Step 4D supported scope')
    if code=='ETL_FAILURE':
        ctx,reason=missing_target_context(reg,claim)
        if reason: return unresolved(result,reason)
        s,used=ctx
        events=load_events(reg,s)
        # A single transaction-level terminal event is required. Conflicting or repeated
        # terminal events cannot establish a unique cause without additional chronology.
        if len(events)!=1: return unresolved(result,'Unique in-scope transaction-level terminal load event required')
        e=events[0]
        if claim['event_id'] is None: return unresolved(result,'Claim must identify the supporting terminal event')
        if e['id']!=claim['event_id']: return unresolved(result,'Claimed event not the qualifying linked event')
        return finish(result,claim,{'event_id':e['id'],'rule_id':None,'cause_code':code},used+[e['id']],e['outcome']=='LOAD_FAILED_FINAL')
    ctx,reason=transform_context(reg,claim)
    if reason: return unresolved(result,reason)
    g,s,t,p=ctx
    rules=active_rules(reg,g,s)
    if len(rules)!=1: return unresolved(result,'Unique effective transformation rule required')
    r=rules[0]
    events=[e for e in reg.operational_events if e['outcome']=='TRANSFORM_APPLIED' and e['source_id']==s['id'] and e['target_id']==t['id'] and s['date']<=e['event_date']<=t['date']]
    if len(events)!=1: return unresolved(result,'Unique time-consistent transaction-level applied transformation trace required')
    e=events[0]
    if claim['event_id']!=e['id'] or e['rule_id']!=r['id']:
        return unresolved(result,'Claimed event or recorded rule not linked to applicable transformation')
    # An applied offset alone is not enough: its predicted output must match the target.
    if s['amount_minor']+e['applied_offset_minor']!=t['amount_minor']:
        return unresolved(result,'Applied trace does not explain observed target amount')
    expected=transform_values(g,s,t,p,r)
    return finish(result,claim,{'event_id':e['id'],'rule_id':r['id'],'cause_code':code},
                  [s['id'],t['id'],p['id'],g['id'],r['id'],e['id']],abs(expected['delta_minor'])>p['tolerance_minor'])


def check_gap(reg,claim,result):
    typ=claim['gap_type']; p=reg.case['policy']; sids,tids=claim['source_ids'],claim['target_ids']
    if typ=='OTHER': return unresolved(result,'Undefined evidence gap')
    if not sids and not tids: return unresolved(result,'Nonempty evidence scope required')
    if claim['missing_evidence_id'] is not None:
        return unresolved(result,'No authoritative expected missing evidence ID contract; use null for category-level gaps')
    s=[reg.get(k,'source') for k in sids]; t=[reg.get(k,'target') for k in tids]
    if any(r['date']>p['cutoff'] for r in s+t): return unresolved(result,'Record outside cutoff')
    used=ids(s)+ids(t)+[p['id']]
    if typ=='SNAPSHOT_INCOMPLETE':
        return finish(result,claim,{},used,not complete(reg))
    if typ=='MATCH_AMBIGUOUS':
        if not complete(reg) or not s or not t: return unresolved(result,'Complete nonempty scopes required')
        groups=relevant_groups(reg,sids,tids)
        if not groups: return unresolved(result,'No authorized group; not evidence of multiple possible matches')
        # Multiple disjoint groups are not ambiguous simply because the claim spans them.
        overlaps=any(set(a['source_ids']) & set(b['source_ids']) or set(a['target_ids']) & set(b['target_ids'])
                     for i,a in enumerate(groups) for b in groups[i+1:])
        if len(groups)>1 and not overlaps: return unresolved(result,'Multiple disjoint groups; no demonstrated ambiguity')
        return finish(result,claim,{},used+ids(groups),overlaps)
    if typ=='ETL_LINK_MISSING':
        ctx,reason=missing_target_context(reg,claim)
        if reason: return unresolved(result,reason)
        row,used=ctx; events=load_events(reg,row)
        # No qualifying linked terminal event exists in supplied evidence. Conflicts are
        # not called missing, since logs exist but are ambiguous.
        if len(events)>1: return unresolved(result,'Conflicting or repeated terminal events; not a missing link')
        return finish(result,claim,{},used+ids(events),not events)
    if typ=='TRANSFORMATION_RULE_MISSING':
        ctx,reason=transform_context(reg,claim)
        if reason: return unresolved(result,reason)
        g,row,target,p=ctx; rules=active_rules(reg,g,row)
        traces=[e for e in reg.operational_events if e['outcome']=='TRANSFORM_APPLIED' and e['source_id']==row['id'] and e['target_id']==target['id'] and row['date']<=e['event_date']<=target['date']]
        if len(traces)!=1: return unresolved(result,'Unique linked trace required to establish that a transformation rule is expected')
        if len(rules)>1: return unresolved(result,'Overlapping rules; not missing rule')
        if rules and traces[0]['rule_id']!=rules[0]['id']: return unresolved(result,'Trace and effective rule disagree; not a simple missing rule')
        return finish(result,claim,{},used+[g['id']]+ids(traces)+ids(rules),not rules)
    ctx,reason=group_context(reg,claim)
    if reason: return unresolved(result,reason)
    g,s,t,p=ctx
    if len(s)!=1 or len(t)!=1: return unresolved(result,'One-to-one scope required')
    row,target=s[0],t[0]; used+=[g['id']]
    if typ=='ACCOUNT_MAPPING_MISSING':
        mappings=[m for m in reg.account_mappings if m['source_account']==row['account'] and m['effective_from']<=row['date']<=m['effective_to']]
        if len(mappings)>1: return unresolved(result,'Overlapping mappings; not missing mapping')
        return finish(result,claim,{},used+ids(mappings),not mappings)
    if typ=='FX_RATE_MISSING':
        fx,terms=special(reg,g)
        if len(fx)!=1 or terms or p['amount_rule'] is not None or row['currency']==target['currency'] or any(r['group_id']==g['id'] for r in reg.transformation_rules):
            return unresolved(result,'Unique applicable cross-currency FX policy required')
        rates=[r for r in reg.fx_rates if r['source_currency']==row['currency'] and r['target_currency']==target['currency'] and r['effective_from']<=row['date']<=r['effective_to']]
        if len(rates)>1: return unresolved(result,'Overlapping FX rates; not missing rate')
        return finish(result,claim,{},used+[fx[0]['id']]+ids(rates),not rates)
    return unresolved(result,'Unsupported evidence gap')


def check_claim(reg,claim):
    typ=claim['claim_type']; result=result_for(claim)
    errors=reg.reference_errors(claim)
    if errors:
        result['citation_errors']=errors
        return unresolved(result,'Unresolved or wrong-side record/citation reference')
    if typ not in TYPES_4D:
        # No silent identity/FX/settlement arithmetic on transformation groups.
        if typ in ('AMOUNT_MISMATCH','WITHIN_TOLERANCE','GROUP_MATCH','PARTIAL_SETTLEMENT','FX_EXPECTED_AMOUNT_MISMATCH'):
            groups=relevant_groups(reg,claim['source_ids'],claim['target_ids'])
            if any(r['group_id'] in ids(groups) for r in reg.transformation_rules):
                return unresolved(result,'Transformation scope requires dedicated transformation verification')
        return check_4c(reg,claim)
    if typ=='CAUSE_ASSERTION':
        checked=check_cause(reg,claim,result)
        if checked['verdict']=='UNVERIFIABLE':
            checked['evidence_to_review']={
                'ETL_FAILURE':['Complete scoped source/target snapshots and unique reference multiplicity rule','Unique transaction-linked terminal load event within cutoff'],
                'TRANSFORMATION_ERROR':['Unique effective transformation rule and authorized match group','Unique linked applied-offset trace consistent with target amount and dates']
            }.get(claim['cause_code'],['Supported causal mechanism and evidence contract required'])
        return checked
    if typ=='TRANSFORMATION_MISMATCH': return check_transform(reg,claim,result)
    checked=check_gap(reg,claim,result)
    if checked['verdict']=='VERIFIED':
        checked['evidence_to_review']={
            'FX_RATE_MISSING':['Unique effective directed FX rate for source date'],
            'ACCOUNT_MAPPING_MISSING':['Unique effective source-to-target account mapping'],
            'ETL_LINK_MISSING':['Transaction-linked terminal load event within cutoff'],
            'TRANSFORMATION_RULE_MISSING':['Unique effective transformation rule for authorized group'],
            'MATCH_AMBIGUOUS':['Authoritative nonoverlapping group membership'],
            'SNAPSHOT_INCOMPLETE':['Complete scoped source and target snapshots or explicit completeness attestations']
        }[claim['gap_type']]
    return checked


def evaluate(case,response,validator):
    reg=Step4DRegistry(case)
    errors=response_errors(response,case['case_id'],validator)
    return {'case_id':case['case_id'],'status':'INVALID_RESPONSE' if errors else 'DEVELOPMENT_ONLY',
            'structural_errors':errors,'checks':[] if errors else [check_claim(reg,c) for c in response['claims']],
            'accepted':False,'completeness_evaluated':False,
            'reason':'Full-explanation acceptance and completeness not implemented in Step 4D'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',required=True)
    parser.add_argument('--response',required=True)
    parser.add_argument('--schema',default='benchmarks/protocol/CLAIM_SCHEMA.json')
    args=parser.parse_args()
    try: result=evaluate(load_json(args.case),load_json(args.response),make_validator(args.schema))
    except (ValueError,OSError) as exc: parser.exit(2,f'Input/JSON error: {exc}\n')
    print(json.dumps(result,indent=2))
    return 1 if result['status']=='INVALID_RESPONSE' else 0


if __name__=='__main__':
    raise SystemExit(main())
