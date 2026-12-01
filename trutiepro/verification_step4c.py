"""Additive Step 4C: bounded FX, partial settlements and authorized group totals."""
import argparse
import json
from .claim_validation import load_json, make_validator, response_errors
from .evidence_registry import require, valid_id, valid_date
from .verification_step4b import (Step4BRegistry, check_claim as check_4b,
    result_for, unresolved, finish, relevant_groups, complete, ids)

TYPES_4C = frozenset({'FX_EXPECTED_AMOUNT_MISMATCH', 'PARTIAL_SETTLEMENT', 'GROUP_MATCH'})
AMOUNT_TYPES = frozenset({'AMOUNT_MISMATCH', 'WITHIN_TOLERANCE'})


class Step4CRegistry(Step4BRegistry):
    def __init__(self, case):
        require(isinstance(case, dict), 'Case must be an object')
        fields = {'fx_rates', 'fx_policies', 'settlement_terms'}
        super().__init__({k:v for k,v in case.items() if k not in fields})
        self.fx_rates = case.get('fx_rates', [])
        self.fx_policies = case.get('fx_policies', [])
        self.settlement_terms = case.get('settlement_terms', [])
        for field in fields:
            require(isinstance(case.get(field, []), list), f'{field} must be a list')
        for r in self.fx_rates:
            require(isinstance(r, dict) and set(r)=={'id','source_currency','target_currency','effective_from','effective_to','rate_numerator','rate_denominator'}, 'Invalid FX rate fields')
            require(r['source_currency'] in ('USD','EUR') and r['target_currency'] in ('USD','EUR') and r['source_currency']!=r['target_currency'], 'Invalid FX currency pair')
            require(all(type(r[k]) is int and r[k]>0 for k in ('rate_numerator','rate_denominator')), 'FX rate must be a positive rational')
            require(valid_date(r['effective_from']) and valid_date(r['effective_to']) and r['effective_from']<=r['effective_to'], 'Invalid FX effective dates')
            self.add('fx_rate',r)
        for p in self.fx_policies:
            require(isinstance(p,dict) and set(p)=={'id','group_id','rate_date_basis','rounding'}, 'Invalid FX policy fields')
            require(valid_id(p['group_id']) and self.get(p['group_id'],'group') is not None, 'Unknown FX policy group')
            require(p['rate_date_basis']=='SOURCE_DATE' and p['rounding'] in ('HALF_UP','HALF_EVEN'), 'Unsupported FX policy')
            self.add('fx_policy',p)
        for t in self.settlement_terms:
            require(isinstance(t,dict) and set(t)=={'id','group_id','basis','partial_allowed'}, 'Invalid settlement terms fields')
            require(valid_id(t['group_id']) and self.get(t['group_id'],'group') is not None, 'Unknown settlement group')
            require(t['basis']=='SOURCE_INVOICE_TARGET_PAYMENTS' and type(t['partial_allowed']) is bool, 'Unsupported settlement terms')
            self.add('settlement_terms',t)


def group_context(reg, claim):
    """No inferred matches. Return a unique exact, eligible group or a reason."""
    sids,tids = claim['source_ids'],claim['target_ids']
    if not sids or not tids or not complete(reg):
        return None, 'Complete snapshots and nonempty source/target scopes required'
    groups = relevant_groups(reg,sids,tids)
    if len(groups)!=1 or set(groups[0]['source_ids'])!=set(sids) or set(groups[0]['target_ids'])!=set(tids):
        return None, 'Unique authorized exact group required; partial or overlapping scopes are insufficient'
    g = groups[0]
    s,t = [reg.get(k,'source') for k in sids],[reg.get(k,'target') for k in tids]
    p = reg.case['policy']
    if any(r['date']>p['cutoff'] for r in s+t):
        return None, 'Group member outside declared cutoff'
    return (g,s,t,p), None


def special(reg,g):
    return ([r for r in reg.fx_policies if r['group_id']==g['id']],
            [r for r in reg.settlement_terms if r['group_id']==g['id']])


def round_ratio(n,d,mode):
    """Exact signed rounding. HALF_UP ties away from zero; HALF_EVEN ties to even."""
    q,r=divmod(abs(n),d)
    if 2*r>d or (2*r==d and (mode=='HALF_UP' or q%2==1)):
        q+=1
    return -q if n<0 else q


def check_claim(reg,claim):
    typ=claim['claim_type']
    if typ not in TYPES_4C | AMOUNT_TYPES:
        return check_4b(reg,claim)
    result=result_for(claim)
    errors=reg.reference_errors(claim)
    if errors:
        result['citation_errors']=errors
        return unresolved(result,'Unresolved or wrong-side record/citation reference')
    # Preserve Step 4A's exact one-to-one scope and behavior unless explicit
    # specialized financial semantics conflict with ordinary amount comparison.
    if typ in AMOUNT_TYPES and len(claim['source_ids'])==len(claim['target_ids'])==1:
        groups=relevant_groups(reg,claim['source_ids'],claim['target_ids'])
        if not any(any(special(reg,g)) for g in groups):
            return check_4b(reg,claim)
    context,reason=group_context(reg,claim)
    if reason:
        return unresolved(result,reason)
    g,s,t,p=context
    fx,terms=special(reg,g)
    used=ids(s)+ids(t)+[p['id'],g['id']]
    a,b=sum(r['amount_minor'] for r in s),sum(r['amount_minor'] for r in t)
    tol=p['tolerance_minor']
    if typ=='FX_EXPECTED_AMOUNT_MISMATCH':
        if len(s)!=1 or len(t)!=1 or len(fx)!=1 or terms or p['amount_rule'] is not None:
            return unresolved(result,'Unique one-to-one FX policy, no conflicting amount or settlement rule required')
        sc,tc=s[0]['currency'],t[0]['currency']
        if sc==tc:
            return unresolved(result,'FX rule requires distinct source and target currencies')
        rates=[r for r in reg.fx_rates if r['source_currency']==sc and r['target_currency']==tc and r['effective_from']<=s[0]['date']<=r['effective_to']]
        if len(rates)!=1:
            return unresolved(result,'Unique effective FX rate for declared currency pair and source date required')
        r=rates[0]
        expected=round_ratio(a*r['rate_numerator'],r['rate_denominator'],fx[0]['rounding'])
        delta=b-expected
        return finish(result,claim,{'currency':tc,'source_currency':sc,'target_currency':tc,
            'source_amount_minor':a,'target_amount_minor':b,'expected_target_minor':expected,
            'delta_minor':delta,'tolerance_minor':tol,'rate_numerator':r['rate_numerator'],
            'rate_denominator':r['rate_denominator']},used+[fx[0]['id'],r['id']],abs(delta)>tol)
    currencies={r['currency'] for r in s+t}
    if len(currencies)!=1 or p['amount_rule']!='IDENTITY' or fx:
        return unresolved(result,'Same-currency identity policy without conflicting FX rules required')
    currency=next(iter(currencies))
    if typ=='PARTIAL_SETTLEMENT':
        if len(s)!=1 or len(terms)!=1 or not terms[0]['partial_allowed']:
            return unresolved(result,'Unique authorized partial settlement terms and one invoice required')
        if a<=0 or any(r['amount_minor']<=0 for r in t) or any(r['date']<s[0]['date'] for r in t):
            return unresolved(result,'Only positive invoice and subsequent positive payments are supported')
        return finish(result,claim,{'currency':currency,'expected_target_minor':a,
            'target_amount_minor':b,'outstanding_minor':a-b},used+[terms[0]['id']],0<b<a and a-b>tol)
    if terms:
        return unresolved(result,'Settlement semantics require a dedicated check, not generic group totals')
    delta=b-a
    computed={'currency':currency,'source_amount_minor':a,'target_amount_minor':b,
              'expected_target_minor':a,'delta_minor':delta,'tolerance_minor':tol}
    if typ=='GROUP_MATCH':
        computed['match_group_id']=g['id']
        predicate=abs(delta)<=tol
    elif typ=='AMOUNT_MISMATCH':
        predicate=abs(delta)>tol
    else:
        predicate=0<abs(delta)<=tol
    return finish(result,claim,computed,used,predicate)


def evaluate(case,response,validator):
    reg=Step4CRegistry(case)
    errors=response_errors(response,case['case_id'],validator)
    return {'case_id':case['case_id'],'status':'INVALID_RESPONSE' if errors else 'DEVELOPMENT_ONLY',
            'structural_errors':errors,'checks':[] if errors else [check_claim(reg,c) for c in response['claims']],
            'accepted':False,'completeness_evaluated':False,
            'reason':'Full-explanation acceptance and completeness not implemented in Step 4C'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',required=True)
    parser.add_argument('--response',required=True)
    parser.add_argument('--schema',default='benchmarks/protocol/CLAIM_SCHEMA.json')
    args=parser.parse_args()
    try:
        result=evaluate(load_json(args.case),load_json(args.response),make_validator(args.schema))
    except (ValueError,OSError) as exc:
        parser.exit(2,f'Input/JSON error: {exc}\n')
    print(json.dumps(result,indent=2))
    return 1 if result['status']=='INVALID_RESPONSE' else 0


if __name__=='__main__':
    raise SystemExit(main())
