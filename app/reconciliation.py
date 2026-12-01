"""Single-case reconciliation workspace. Uses frozen engine, no network or writes."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
from app.backend import rules_only, verify_text
from app.ingestion import bundle_id, validate_bundle


def inventory(case):
    """Raw supplied record totals by currency; not reconciled balances."""
    totals = defaultdict(lambda: {'source_count': 0, 'target_count': 0,
                                  'source_minor': 0, 'target_minor': 0})
    for side in ('source', 'target'):
        for record in case[side]:
            row = totals[record['currency']]
            row[side + '_count'] += 1
            row[side + '_minor'] += record['amount_minor']
    return [{'currency': cur, **totals[cur]} for cur in sorted(totals)]


def run_workspace(case, plan):
    """Return a bound snapshot; do not infer new scopes or release unchecked claims."""
    case, plan = validate_bundle(deepcopy({'case': case, 'assessment_plan': plan}))
    result = rules_only(case, plan)
    report = verify_text(case, plan, json.dumps(result['response'], allow_nan=False))
    if report['status'] != result['verification_status']:
        raise ValueError('Rules-only replay status mismatch; no workspace result released.')
    claims = result['response']['claims']
    checks = report.get('checks', [])
    if [c['claim_id'] for c in claims] != [c['claim_id'] for c in checks]:
        raise ValueError('Claim/check alignment mismatch; no workspace result released.')
    rows = []
    for claim, check in zip(claims, checks):
        rows.append({'claim_id': claim['claim_id'], 'observation': claim['claim_type'],
                     'verdict': check['verdict'], 'source_ids': ', '.join(claim['source_ids']),
                     'target_ids': ', '.join(claim['target_ids']),
                     'reason': check['reason'], 'evidence_used': ', '.join(check['evidence_used'])})
    return {'bundle_sha256': bundle_id(case, plan), 'case_id': case['case_id'],
            'mode': 'RULES_ONLY_LOCAL_DEMO', 'inventory': inventory(case),
            'scope_count': len(plan['checks']), 'observations': rows,
            'verdict_counts': dict(Counter(r['verdict'] for r in rows)),
            'response': result['response'], 'verification': report}


def matches_active(snapshot, case, plan):
    return bool(snapshot and snapshot.get('bundle_sha256') == bundle_id(case, plan))
