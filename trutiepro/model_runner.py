"""Run real LLM predictions without giving the model the ground-truth file.
Requires an API key and a supported model ID. No third-party Python packages.
"""
import argparse, datetime, hashlib, json, os, time, urllib.request, urllib.error
from pathlib import Path
from .generate import load
from .core import LABELS

PROMPT = '''You are a financial reconciliation analyst. For each supplied case, return only a JSON object with one field, "claims", a list of reason codes. Use all and only the observations justified by the supplied source records, target records and reconciliation policy. Do not invent causal events. More than one reason can apply. Each reference expects one target record. Amounts are integer minor units; account_map maps source to expected target accounts; fx_rates are target units per source unit, as numerator and denominator; apply the declared tolerance. Use NO_DISCREPANCY only when no other observation applies. Codes:
NO_DISCREPANCY: available records match the policy.
MISSING_TARGET: eligible source without corresponding target.
MISSING_SOURCE: target without corresponding source.
AFTER_CUTOFF: absent target consistent with source date after cutoff.
DUPLICATE_TARGET: identical target records repeated for a reference.
ACCOUNT_MISMATCH: target account does not match expected mapping.
AMOUNT_MISMATCH: same-currency difference exceeds tolerance.
WITHIN_TOLERANCE: nonzero amount difference within tolerance.
FX_EXPECTED_AMOUNT_MISMATCH: cross-currency amount differs from reference-rate implied amount beyond tolerance.
FX_RATE_UNAVAILABLE: cross-currency comparison lacks required reference rate.
SYSTEM_OUTAGE: a system outage is established by evidence.
MANUAL_ENTRY_ERROR: a human entry error is established by evidence.
Do not include Markdown, prose, or any other fields.'''

def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def request(provider,model,key,case):
    content=json.dumps(case,sort_keys=True,separators=(',',':'))
    if provider=='openai':
        url='https://api.openai.com/v1/chat/completions'
        payload={'model':model,'messages':[{'role':'system','content':PROMPT},{'role':'user','content':content}], 'response_format':{'type':'json_object'}}
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'}
    else:
        url='https://api.anthropic.com/v1/messages'
        payload={'model':model,'max_tokens':1024,'system':PROMPT,'messages':[{'role':'user','content':content}]}
        headers={'x-api-key':key,'anthropic-version':'2023-06-01','Content-Type':'application/json'}
    req=urllib.request.Request(url,json.dumps(payload).encode(),headers,method='POST')
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req,timeout=120) as r: raw=json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (408,429,500,502,503,504) or attempt==4: raise RuntimeError(f'HTTP {e.code}') from e
        except (TimeoutError,urllib.error.URLError) as e:
            if attempt==4: raise RuntimeError(type(e).__name__) from e
        time.sleep(2**attempt)
    try:
        if provider=='openai': answer=raw['choices'][0]['message']['content']
        else: answer=''.join(x['text'] for x in raw['content'] if x['type']=='text')
        parsed=json.loads(answer)
        if not isinstance(parsed,dict) or set(parsed)!= {'claims'}: raise ValueError('Unexpected schema')
        claims=parsed['claims']
    except (KeyError,IndexError,ValueError,TypeError): claims=None
    return {'case_id':case['case_id'],'claims':claims,'returned_model':raw.get('model'),'response_id':raw.get('id'),'completed_utc':utc(),'raw_response':raw}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--provider',choices=['openai','anthropic'],required=True); p.add_argument('--model',required=True); p.add_argument('--cases',default='data/cases.jsonl'); p.add_argument('--out',required=True); p.add_argument('--limit',type=int); p.add_argument('--delay',type=float,default=0); a=p.parse_args()
    key=os.environ.get('OPENAI_API_KEY' if a.provider=='openai' else 'ANTHROPIC_API_KEY')
    if not key: p.error('Set the provider API key in your environment first.')
    cases=load(a.cases); cases=cases[:a.limit] if a.limit is not None else cases
    if not cases: p.error('No cases selected')
    out=Path(a.out); out.parent.mkdir(parents=True,exist_ok=True); meta=out.with_suffix('.manifest.json'); errors=out.with_suffix('.errors.jsonl')
    config={'provider':a.provider,'requested_model':a.model,'input_sha256':sha(a.cases),'prompt':PROMPT,'limit':a.limit,'requested_cases':len(cases),'runner_version':'0.1.2','runner_sha256':sha(__file__)}
    if meta.exists():
        previous=json.loads(meta.read_text(encoding='utf-8'))
        if any(previous.get(k)!=v for k,v in config.items()): p.error('Existing run configuration differs. Choose a new output file.')
        started=previous['started_utc']
    else:
        if out.exists(): p.error('Output exists without manifest. Choose a new output file.')
        started=utc(); meta.write_text(json.dumps({**config,'started_utc':started},indent=2),encoding='utf-8')
    done={x['case_id'] for x in load(out)} if out.exists() else set()
    for i,case in enumerate(cases,1):
        if case['case_id'] in done: continue
        try: row=request(a.provider,a.model,key,case)
        except Exception as e:
            with errors.open('a',encoding='utf-8') as f: f.write(json.dumps({'case_id':case['case_id'],'utc':utc(),'error':str(e)})+'\n')
            print(f'Stopped at {i}/{len(cases)}: {e}. Rerun the same command to resume.'); break
        with out.open('a',encoding='utf-8') as f: f.write(json.dumps(row)+'\n')
        done.add(case['case_id']); print(f'{i}/{len(cases)} {case["case_id"]}',flush=True)
        if a.delay: time.sleep(a.delay)
    meta.write_text(json.dumps({**config,'started_utc':started,'last_run_utc':utc(),'completed_cases':len(done),'complete':len(done)==len(cases),'output_sha256':sha(out) if out.exists() else None},indent=2),encoding='utf-8')
    if len(done)!=len(cases): raise SystemExit(1)
if __name__=='__main__': main()
