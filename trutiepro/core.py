"""Evidence verification for a single reconciliation reference, v0.1.
Money is represented in integer minor units; the supported currencies have two decimals.
"""
from fractions import Fraction

LABELS = (
    'NO_DISCREPANCY','MISSING_TARGET','MISSING_SOURCE','AFTER_CUTOFF',
    'DUPLICATE_TARGET','ACCOUNT_MISMATCH','AMOUNT_MISMATCH','WITHIN_TOLERANCE',
    'FX_EXPECTED_AMOUNT_MISMATCH','FX_RATE_UNAVAILABLE','SYSTEM_OUTAGE','MANUAL_ENTRY_ERROR',
)
TEXT = {
    'NO_DISCREPANCY': 'The available records match the declared reconciliation rules.',
    'MISSING_TARGET': 'An eligible source record has no target record; the underlying cause is not established.',
    'MISSING_SOURCE': 'The target record has no corresponding source record in the supplied snapshot.',
    'AFTER_CUTOFF': 'The source date is later than the declared cutoff, so the absent target is consistent with the cutoff rule.',
    'DUPLICATE_TARGET': 'Multiple identical target records share the same reference.',
    'ACCOUNT_MISMATCH': 'The target account differs from the declared source-to-target account mapping.',
    'AMOUNT_MISMATCH': 'The same-currency amount difference exceeds the declared tolerance; its underlying cause is not established.',
    'WITHIN_TOLERANCE': 'The nonzero amount difference is within the declared tolerance; actual rounding is not independently established.',
    'FX_EXPECTED_AMOUNT_MISMATCH': 'The target amount differs from the amount implied by the supplied FX rate beyond tolerance; the actual applied rate is not established.',
    'FX_RATE_UNAVAILABLE': 'The currencies differ and the required reference FX rate is missing; the amount cannot be fully verified.',
}

def round_half_away(value):
    x = Fraction(value)
    return (1 if x >= 0 else -1) * ((2*abs(x.numerator)+x.denominator)//(2*x.denominator))

def evidence(case):
    """Derive observations from inputs alone, without scenario labels or ground truth."""
    s, t, p = case['source'], case['target'], case['policy']
    supported, unknown = {}, {}
    def add(label, **facts): supported[label] = facts
    if len(s)>1 or (not s and not t): raise ValueError('Unsupported source/target cardinality')
    if len(t)>1 and any(row != t[0] for row in t[1:]): raise ValueError('Nonidentical multiple target records are outside v0.1 scope')
    rows = s+t
    if any(r['ref'] != case['reference'] for r in rows): raise ValueError('Reference mismatch')
    if any(r['currency'] not in ('USD','EUR') for r in rows): raise ValueError('Unsupported currency')
    if not s:
        add('MISSING_SOURCE',source_count=0,target_count=len(t))
    elif not t:
        if s[0]['date'] > p['cutoff']:
            add('AFTER_CUTOFF',source_date=s[0]['date'],cutoff=p['cutoff'],target_count=0)
        else:
            add('MISSING_TARGET',source_date=s[0]['date'],cutoff=p['cutoff'],target_count=0)
    else:
        a,b=s[0],t[0]
        if len(t)>1: add('DUPLICATE_TARGET',reference=case['reference'],target_count=len(t),expected_count=1)
        expected_account=p['account_map'][a['account']]
        if expected_account != b['account']:
            add('ACCOUNT_MISMATCH',expected_account=expected_account,target_account=b['account'])
        cross=a['currency']!=b['currency']
        rate = p['fx_rates'].get(a['currency']+'/'+b['currency']) if cross else [1,1]
        if rate is None:
            facts=dict(source_currency=a['currency'],target_currency=b['currency'],reference_rate=None)
            add('FX_RATE_UNAVAILABLE',**facts)
            unknown['FX_EXPECTED_AMOUNT_MISMATCH']=facts
        else:
            expected=round_half_away(Fraction(a['amount_minor'])*Fraction(*rate))
            delta=b['amount_minor']-expected
            facts=dict(source_amount_minor=a['amount_minor'],target_amount_minor=b['amount_minor'],expected_amount_minor=expected,delta_minor=delta,tolerance_minor=p['tolerance_minor'],reference_rate=rate)
            if abs(delta)>p['tolerance_minor']:
                add('FX_EXPECTED_AMOUNT_MISMATCH' if cross else 'AMOUNT_MISMATCH',**facts)
            elif delta: add('WITHIN_TOLERANCE',**facts)
        if not supported:
            add('NO_DISCREPANCY',source_count=1,target_count=1,expected_account=expected_account,expected_amount_minor=expected,target_amount_minor=b['amount_minor'])
    for label in ('SYSTEM_OUTAGE','MANUAL_ENTRY_ERROR'):
        unknown[label]={'reason':'No system logs or human activity records supplied.'}
    return supported, unknown

def verify(case, claims):
    supported, unknown = evidence(case)
    if not isinstance(claims,list) or not claims or any(not isinstance(x,str) for x in claims) or len(set(claims))!=len(claims):
        return {'status':'invalid','checks':[],'missing_supported_claims':sorted(supported),'verified_claims':sorted(supported),'explanation':None,'data_gap':'FX_RATE_UNAVAILABLE' in supported}
    checks=[]
    for claim in claims:
        if claim in supported: status,facts='supported',supported[claim]
        elif claim in unknown: status,facts='unverifiable',unknown[claim]
        elif claim in LABELS: status,facts='inaccurate',{'reason':'Not supported by the reconciliation observations.'}
        else: status,facts='invalid',{'reason':'Unknown reason code.'}
        checks.append({'claim':claim,'status':status,'evidence':facts})
    missing=sorted(set(supported)-set(claims))
    states={x['status'] for x in checks}
    if 'invalid' in states: status='invalid'
    elif 'inaccurate' in states: status='inaccurate'
    elif 'unverifiable' in states: status='unverifiable'
    elif missing: status='incomplete'
    else: status='accepted'
    # Only the tool's own bounded, canonical text is released. Arbitrary AI prose is not verified.
    return {'status':status,'checks':checks,'missing_supported_claims':missing,
            'verified_claims':sorted(supported),
            'explanation':' '.join(TEXT[x] for x in sorted(supported)) if status=='accepted' else None,
            'data_gap': 'FX_RATE_UNAVAILABLE' in supported}
