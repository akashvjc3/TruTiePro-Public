"""Application-only safety controls. Offline preview is NOT release authorization."""
import os

ALL_PAGES = ('Overview', 'Data workspace', 'Case explorer', 'Reconciliation workspace', 'AI explanation', 'Evidence explorer', 'Benchmark analytics', 'Reports', 'Rules-only analysis', 'Verify a response', 'Development roadmap')
OFFLINE_PAGES = tuple(p for p in ALL_PAGES if p not in ('Data workspace','AI explanation','Verify a response'))
MAX_RESPONSE_BYTES = 200_000


def runtime_mode():
    mode = os.environ.get('TRUTIEPRO_MODE', 'local')
    if mode not in ('local', 'offline-preview'):
        raise ValueError('Unsupported TRUTIEPRO_MODE; use local or offline-preview.')
    return mode


def pages():
    return ALL_PAGES if runtime_mode() == 'local' else OFFLINE_PAGES


def data_modes():
    return ['Synthetic demo', 'Loaded case'] if runtime_mode() == 'local' else ['Synthetic demo']


def response_sources(data_mode, *, last_live=False):
    if runtime_mode() == 'offline-preview':
        return ['Rules-only observations']
    result = ['Rules-only observations', 'Paste structured response']
    if data_mode == 'Synthetic demo':
        result.append('Saved AI demo JSON')
        if last_live:
            result.append('Last live AI result')
    return result


def require_live():
    if runtime_mode() != 'local':
        raise ValueError('Live generation disabled in offline preview.')


def bounded_response(raw):
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_RESPONSE_BYTES:
        raise ValueError('Response must be text of at most 200,000 UTF-8 bytes.')
    return raw
