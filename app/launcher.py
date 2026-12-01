"""Local release-candidate launcher. No hosting or public-release authorization."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[1]
MODES = ('offline-preview', 'local')
KEYS = ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY')


def child_environment(mode, source=None):
    if mode not in MODES:
        raise ValueError('Unsupported mode')
    env = dict(os.environ if source is None else source)
    if mode == 'offline-preview':
        for key in list(env):
            if key.upper() in KEYS:
                del env[key]
    env['TRUTIEPRO_MODE'] = mode
    return env


def command(port=8501):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('Port must be an integer between 1024 and 65535')
    return [sys.executable, '-m', 'streamlit', 'run', str(ROOT/'app/streamlit_app.py'),
            '--server.address', '127.0.0.1', '--server.port', str(port),
            '--browser.gatherUsageStats', 'false', '--server.maxUploadSize', '1']


def preflight():
    from app.backend import demo
    from app.reconciliation import run_workspace
    from app.benchmark_dashboard import load
    versions = {p: version(p) for p in ('streamlit', 'jsonschema', 'altair', 'pandas')}
    if versions['streamlit'] != '1.67.0' or versions['jsonschema'] != '4.26.0':
        raise ValueError('Direct dependency versions differ from app/requirements.txt')
    case, plan = demo('MULTI', 3)
    report = run_workspace(case, plan)['verification']
    if report['status'] != 'ACCEPTED' or report['reconciliation_resolved'] is not False:
        raise ValueError('Deterministic smoke check failed')
    bundle = load()
    return {'status': 'LOCAL_PREFLIGHT_PASS', 'python': sys.version.split()[0],
            'versions': versions, 'outputs': bundle['groups']['all']['n'],
            'cases': bundle['cases'], 'actual_generation_requests': 0,
            'public_release_authorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=MODES, default='offline-preview')
    parser.add_argument('--port', type=int, default=8501)
    parser.add_argument('--check', action='store_true', help='Verify installed dependencies, demo and aggregate data; no server or model requests')
    args = parser.parse_args()
    try:
        cmd = command(args.port)
        if args.check:
            print(json.dumps(preflight(), indent=2))
            return 0
        return subprocess.call(cmd, cwd=ROOT, env=child_environment(args.mode))
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        print('Launcher blocked: '+type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
