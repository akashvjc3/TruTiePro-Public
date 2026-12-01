"""Versioned, narrow contextual-citation policy for development evaluation."""
from copy import deepcopy
from .claim_validation import response_errors
from .verification_step4d import Step4DRegistry
from .verification_step4b import complete, rows_for, ids, relevant_groups
from .verification_step4e import evaluate as strict_evaluate, digest

VERSION = 'step7b-context-v1'
TYPES = {'AMOUNT_MISMATCH', 'WITHIN_TOLERANCE', 'ACCOUNT_MISMATCH'}


def contextual_refs(reg, claim):
    """A consistent multiplicity rule supports record identity, not arithmetic.
    Only a complete, unique same-reference one-to-one group qualifies.
    """
    sids, tids = claim['source_ids'], claim['target_ids']
    if claim['claim_type'] not in TYPES or len(sids)!=1 or len(tids)!=1 or not complete(reg):
        return []
    s,t = reg.get(sids[0], 'source'),reg.get(tids[0], 'target')
    if s is None or t is None or s['reference'] != t['reference']:
        return []
    ref=s['reference']; groups=relevant_groups(reg,sids,tids)
    if len(groups)!=1 or set(groups[0]['source_ids'])!=set(sids) or set(groups[0]['target_ids'])!=set(tids):
        return []
    if set(ids(rows_for(reg,'source',ref)))!=set(sids) or set(ids(rows_for(reg,'target',ref)))!=set(tids):
        return []
    rules=[r for r in reg.reference_rules if r['reference']==ref]
    if len(rules)!=1 or rules[0]['expected_source_count']!=1 or rules[0]['expected_target_count']!=1:
        return []
    return [i for i in claim.get('evidence_refs',[]) if i==rules[0]['id']]


def evaluate(case,response,plan,validator):
    strict = strict_evaluate(case,response,plan,validator)
    normalized=deepcopy(response); contexts=[]
    if not response_errors(response,case['case_id'],validator):
        reg=Step4DRegistry(case)
        for c in normalized['claims']:
            context=contextual_refs(reg,c)
            contexts.append(context)
            if context:
                c['evidence_refs']=[i for i in c['evidence_refs'] if i not in context]
    checked=strict_evaluate(case,normalized,plan,validator)
    checked['version']=VERSION
    checked['hashes']['evaluated_projection_sha256']=checked['hashes']['response_sha256']
    checked['hashes']['response_sha256']=digest(response)
    checked['strict_status']=strict['status']
    checked['citation_policy']='Contextual multiplicity is separate from direct proof; explicit source/target IDs remain mandatory per schema. Optional citations are not required to enumerate all supporting evidence.'
    for c, r, old, context in zip(response.get('claims',[]) if isinstance(response,dict) else [], checked['checks'],strict['checks'],contexts):
        r['contextual_evidence_refs']=context
        r['original_evidence_refs']=c.get('evidence_refs',[])
        r['direct_evidence_refs']=[i for i in c.get('evidence_refs',[]) if i in r['evidence_used']]
        r['strict_verdict']=old['verdict']
        r['strict_citation_errors']=old['citation_errors']
        r['citation_attribution']='DIRECT_PRESENT' if r['direct_evidence_refs'] else ('CONTEXT_ONLY' if context else ('OMITTED' if not c.get('evidence_refs') else 'NO_DIRECT_SUPPORT'))
    return checked
