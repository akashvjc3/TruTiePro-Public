"""Development pilot with sanitized HTTP error details; no automatic retries."""
import json
import re
from urllib.error import HTTPError
from . import finexplainbench_pilot as pilot

LIMIT = 65536

def clean(value, key):
    if not isinstance(value, str):
        return value if type(value) is int else None
    if key:
        value = value.replace(key, '[REDACTED]')
    value = re.sub(r'(?i)\b(?:sk-[\w-]+|AIza[\w-]+|Bearer\s+[\w.\-]+)', '[REDACTED]', value)
    value = re.sub(r'(?i)(?:api[_ -]?key|access[_ -]?token|authorization)\s*[:=]\s*[\w.\-]+', '[REDACTED]', value)
    value = re.sub(r'https?://[^\s"<>]+', '[URL]', value)
    value = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[EMAIL]', value)
    return value[:1500]

def details(exc, key):
    result = {}
    try:
        raw = exc.read(LIMIT+1)
        if len(raw) > LIMIT:
            return {'error_body_status':'TOO_LARGE'}
        obj = json.loads(raw)
        err = obj.get('error', {}) if isinstance(obj, dict) else {}
        if not isinstance(err, dict):
            return {'error_body_status':'UNRECOGNIZED'}
        for name in ('type','code','status','param','message'):
            if name in err:
                result['provider_'+name] = clean(err[name], key)
        extra = err.get('details')
        if isinstance(extra, dict) and 'error_code' in extra:
            result['provider_detail_code'] = clean(extra['error_code'], key)
        # Gemini quota errors can include structured quota violations.
        if isinstance(extra, list):
            violations = []
            for item in extra:
                if not isinstance(item, dict):
                    continue
                for v in item.get('violations', []) if isinstance(item.get('violations'), list) else []:
                    if isinstance(v, dict):
                        violations.append({k:clean(v[k], key) for k in ('quotaMetric','quotaId','quotaValue') if k in v})
            if violations:
                result['quota_violations'] = violations[:10]
        return result or {'error_body_status':'NO_RECOGNIZED_FIELDS'}
    except (OSError, ValueError, TypeError):
        return {'error_body_status':'UNREADABLE'}

def main(argv=None):
    original_call, original_error = pilot.call, pilot.safe_error
    def diagnostic_call(url, provider, key, body=None):
        try:
            return original_call(url, provider, key, body)
        except HTTPError as exc:
            exc.pilot_diagnostics = details(exc, key)
            raise
    def diagnostic_error(exc):
        return {**original_error(exc), **getattr(exc, 'pilot_diagnostics', {})}
    pilot.call, pilot.safe_error = diagnostic_call, diagnostic_error
    try:
        return pilot.main(argv)
    finally:
        pilot.call, pilot.safe_error = original_call, original_error

if __name__ == '__main__':
    raise SystemExit(main())
