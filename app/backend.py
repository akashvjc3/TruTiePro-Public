"""Step 11A offline application adapter; never modifies research artifacts."""
from pathlib import Path
from app.security import bounded_response
import random
from trutiepro.finexplainbench_dataset import COUNTS, make_case
from trutiepro.finexplainbench_step7d import baseline
from trutiepro.claim_validation import make_validator, parse_json, response_errors
from trutiepro.verification_step7b import evaluate

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'benchmarks/protocol/CLAIM_SCHEMA.json'
SCENARIOS = tuple(sorted(COUNTS))


def demo(scenario: str, variant: int = 3):
    if scenario not in SCENARIOS or not 0 <= variant <= 20:
        raise ValueError('Unknown demo scenario or variant')
    # Independent synthetic demo namespace; not a formal benchmark job.
    case, plan, _, _ = make_case(scenario, variant, random.Random(9102026 + variant), f'DEMO-{scenario}-{variant:02d}')
    return case, plan


def rules_only(case, plan):
    return baseline(case, plan, make_validator(SCHEMA))


def verify_text(case, plan, raw):
    validator = make_validator(SCHEMA)
    response = parse_json(bounded_response(raw))
    errors = response_errors(response, case['case_id'], validator)
    if errors:
        return {'status': 'INVALID_RESPONSE', 'errors': errors}
    return evaluate(case, response, plan, validator)
