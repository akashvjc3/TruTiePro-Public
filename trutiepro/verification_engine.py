"""Step 4A bounded typed-claim evaluator. Never accepts whole explanations.

Only AMOUNT_MISMATCH and WITHIN_TOLERANCE on explicit complete one-to-one
identity matches are implemented. All other claim types remain unverifiable
in this development slice. Do not use this module for formal benchmark scoring.
"""
import argparse
import json
from .claim_validation import load_json, make_validator, response_errors
from .evidence_registry import EvidenceRegistry

SUPPORTED_TYPES = frozenset(('AMOUNT_MISMATCH', 'WITHIN_TOLERANCE'))


def check_claim(reg, claim):
    result = {'claim_id':claim['claim_id'], 'claim_type':claim['claim_type'],
              'verdict':'UNVERIFIABLE', 'reason':'', 'computed':None,
              'citation_errors':[], 'evidence_used':[]}
    errors = reg.reference_errors(claim)
    if errors:
        result.update(reason='Unresolved or wrong-side record/citation reference', citation_errors=errors)
        return result
    if claim['claim_type'] not in SUPPORTED_TYPES:
        result['reason'] = 'NOT_IMPLEMENTED_IN_STEP_4A'
        return result
    p = reg.case['policy']
    sids,tids = claim['source_ids'],claim['target_ids']
    if len(sids)!=1 or len(tids)!=1:
        result['reason'] = 'One-to-one amount scope required'
        return result
    s,t = reg.get(sids[0],'source'),reg.get(tids[0],'target')
    related = [g for g in reg.case['match_groups'] if set(sids)&set(g['source_ids']) or set(tids)&set(g['target_ids'])]
    if len(related)!=1 or related[0]['source_ids']!=sids or related[0]['target_ids']!=tids:
        result['reason'] = 'Unique authorized one-to-one group not established'
        return result
    g = related[0]
    if p['source_complete'] is not True or p['target_complete'] is not True or p['amount_rule'] != 'IDENTITY':
        result['reason'] = 'Complete snapshots and identity amount policy required'
        return result
    if s['date']>p['cutoff'] or t['date']>p['cutoff']:
        result['reason'] = 'Record outside declared cutoff'
        return result
    if s['currency']!=t['currency']:
        result['reason'] = 'Cross-currency calculation not implemented in Step 4A'
        return result
    expected = s['amount_minor']
    delta = t['amount_minor'] - expected
    tol = p['tolerance_minor']
    computed = {'currency':s['currency'], 'source_amount_minor':s['amount_minor'],
                'target_amount_minor':t['amount_minor'], 'expected_target_minor':expected,
                'delta_minor':delta, 'tolerance_minor':tol}
    used = [s['id'],t['id'],p['id'],g['id']]
    unrelated = [i for i in claim.get('evidence_refs',[]) if i not in used]
    result.update(computed=computed, evidence_used=used,
                  citation_errors=[f'Unrelated citation: {i}' for i in unrelated])
    wrong = [k for k,v in computed.items() if claim[k]!=v]
    predicate = abs(delta)>tol if claim['claim_type']=='AMOUNT_MISMATCH' else 0<abs(delta)<=tol
    if wrong or not predicate:
        result.update(verdict='CONTRADICTED',reason='Incorrect fields: '+', '.join(wrong) if wrong else 'Claim type does not match recomputed tolerance condition')
    elif unrelated:
        result['reason'] = 'Unrelated evidence citation blocks verification'
    else:
        result.update(verdict='VERIFIED',reason='Typed fields and tolerance condition match the declared evidence')
    return result


def evaluate(case, response, validator):
    reg = EvidenceRegistry(case)
    errors = response_errors(response,case['case_id'],validator)
    return {'case_id':case['case_id'], 'status':'INVALID_RESPONSE' if errors else 'DEVELOPMENT_ONLY',
            'structural_errors':errors, 'checks':[] if errors else [check_claim(reg,c) for c in response['claims']],
            'accepted':False,'completeness_evaluated':False,
            'reason':'Full-explanation acceptance and completeness not implemented in Step 4A'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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
