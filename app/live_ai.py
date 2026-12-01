"""Single explicit model call for built-in synthetic demos, separate from formal research."""
import os
import re
import time
import uuid
from copy import deepcopy
from app.backend import demo, SCHEMA
from app.security import require_live, bounded_response
from app.ingestion import bundle_id, validate_bundle
from trutiepro import finexplainbench_pilot as p
from trutiepro.finexplainbench_step7a import RUNS
from trutiepro.claim_validation import parse_json, make_validator, response_errors
from trutiepro.verification_step7b import evaluate

MODELS = {k: v[1] for k, v in RUNS.items()}
MODE = 'APPLICATION_LIVE_SYNTHETIC_DEMO_NOT_BENCHMARK'
MAX_REQUEST_BYTES = 48 * 1024


def prepare(case, plan, provider, condition):
    """Only exact built-in demo data can be sent; no references or benchmark outputs."""
    case, plan = validate_bundle(deepcopy({'case': case, 'assessment_plan': plan}))
    match = re.fullmatch(r'DEMO-([A-Z_]+)-(\d{2})', case['case_id'])
    if not match or (case, plan) != demo(match[1], int(match[2])):
        raise ValueError('Live AI is limited to unmodified built-in synthetic demo cases in this build.')
    if provider not in MODELS or condition not in ('A', 'B'):
        raise ValueError('Unsupported provider or prompt condition.')
    model = MODELS[provider]
    validator = make_validator(SCHEMA)
    url, body = p.request_spec(provider, model, p.prompt(case, plan, validator.schema, condition))
    encoded = p.packed(body)
    if len(encoded.encode('utf-8')) > MAX_REQUEST_BYTES:
        raise ValueError('Request exceeds application size limit.')
    return {'mode': MODE, 'bundle_sha256': bundle_id(case, plan), 'case_id': case['case_id'],
            'provider': provider, 'model_requested': model, 'condition': condition,
            'url': url, 'body': body, 'body_sha256': p.digest(encoded)}


def result_matches(result, request):
    return bool(result and all(result.get(k) == request[k] for k in (
        'mode', 'bundle_sha256', 'provider', 'model_requested', 'condition', 'body_sha256')))


def run(case, plan, request, consent=False, transport=None, local_metadata=None):
    """Rebuild exact request before sending, preserve invalid output, never retry or repair."""
    require_live()
    if consent is not True:
        raise ValueError('Explicit consent is required for each manual generation.')
    expected = prepare(case, plan, request['provider'], request['condition'])
    if request != expected:
        raise ValueError('Prepared request differs from the active synthetic case or configuration.')
    provider = request['provider']
    key = os.environ.get(p.KEYS[provider], '').strip() if provider in p.KEYS else ''
    if provider in p.KEYS and not key:
        raise ValueError('Missing provider API key in application process environment.')
    transport = p.call if transport is None else transport
    local_metadata = p.local_info if local_metadata is None else local_metadata
    result = {k: v for k, v in request.items() if k not in ('body', 'url')}
    result.update(attempt_id=str(uuid.uuid4()), started_at_utc=p.utc(), generation_attempted=False,
                  response_status='PREFLIGHT_FAILED', verification=None, raw_text=None,
                  independent_review_complete=False)
    start = time.monotonic()
    try:
        if provider == 'ollama':
            result['local_model'] = local_metadata(request['model_requested'])
        result['generation_attempted'] = True
        raw, ids = transport(request['url'], provider, key, request['body'])
        # Retain extracted output and provenance, not credentials or provider error body.
        txt, finish, returned, usage, rid, done = p.extract(provider, raw)
        result.update(raw_text=txt, finish=finish, model_returned=returned, usage=usage,
                      response_id=rid, request_ids=ids, normally_completed=done)
        if returned != request['model_requested']:
            result['response_status'] = 'MODEL_ID_MISMATCH'
        elif not done:
            result['response_status'] = 'NONCOMPLETE_GENERATION'
        else:
            try:
                response = parse_json(bounded_response(txt))
            except (ValueError, TypeError, RecursionError):
                result['response_status'] = 'JSON_INVALID'
            else:
                v = make_validator(SCHEMA)
                errors = response_errors(response, case['case_id'], v)
                result['structural_errors'] = errors
                result['response_status'] = 'SCHEMA_INVALID' if errors else 'SCHEMA_VALID'
                if not errors:
                    result['verification'] = evaluate(case, response, plan, v)
    except Exception as exc:
        # Fail closed. An interrupted call may have been billed. Never auto-resubmit.
        result['response_status'] = ('GENERATION_OR_PROCESSING_FAILED' if result['generation_attempted']
                                     else 'PREFLIGHT_FAILED')
        result['error'] = p.safe_error(exc)
        result['verification'] = None
    result.update(ended_at_utc=p.utc(), latency_seconds=round(time.monotonic()-start, 3))
    return result
