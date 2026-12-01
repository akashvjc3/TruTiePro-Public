"""Step 6 development-only API smoke test. Never loads the formal dataset or reference files."""
import argparse
import getpass
import hashlib
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .claim_validation import parse_json, make_validator, response_errors
from .finexplainbench_dataset import make_case
from .verification_step4e import evaluate

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'benchmarks/protocol/CLAIM_SCHEMA.json'
PROMPTS = ROOT / 'benchmarks/prompts'
KEYS = {'openai':'OPENAI_API_KEY','anthropic':'ANTHROPIC_API_KEY','gemini':'GEMINI_API_KEY'}
LIST = {'openai':'https://api.openai.com/v1/models', 'anthropic':'https://api.anthropic.com/v1/models?limit=100', 'gemini':'https://generativelanguage.googleapis.com/v1beta/models?pageSize=100', 'ollama':'http://127.0.0.1:11434/api/tags'}
MAX_OUTPUT = 4096
TIMEOUT = 180
ANTHROPIC_VERSION = '2026-10-21'


def utc():
    return datetime.now(timezone.utc).isoformat()


def packed(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(x):
    return hashlib.sha256(x.encode('utf-8')).hexdigest()


def write(path, obj):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n')


def fixture():
    # Fixed seed separate from the formal seed. Only the first two returned objects are used.
    case, plan, _, _ = make_case('MULTI', 3, random.Random(761903), 'PILOT6-MULTI-001')
    return case, plan


def prompt(case, plan, schema, condition):
    if condition not in ('A','B'):
        raise ValueError('Unknown condition')
    common = (PROMPTS/'STEP6_COMMON.txt').read_text(encoding='utf-8')
    extra = (PROMPTS/f'STEP6_{condition}.txt').read_text(encoding='utf-8')
    return common+'\n'+extra+'\n'+packed({'case':case,'assessment_plan':plan,'response_schema':schema})


def headers(provider, key):
    h={'Content-Type':'application/json'}
    if provider in ('openai','anthropic'): h['Authorization']='Bearer '+key
    if provider=='anthropic': h['anthropic-version']=ANTHROPIC_VERSION
    if provider=='gemini': h['x-goog-api-key']=key
    return h


def request_spec(provider, model, text):
    if not re.fullmatch(r'[A-Za-z0-9_.:-]+', model):
        raise ValueError('Use a plain model ID without a models/ prefix')
    messages=[{'role':'user','content':text}]
    if provider=='openai':
        return 'https://api.openai.com/v1/responses', {'model':model,'input':text,'max_output_tokens':MAX_OUTPUT,'store':False}
    if provider=='anthropic':
        return 'https://api.anthropic.com/v1/messages', {'model':model,'messages':messages,'max_tokens':MAX_OUTPUT,'stream':False}
    if provider=='gemini':
        return 'https://generativelanguage.googleapis.com/v1beta/models/'+urllib.parse.quote(model,safe='')+':generateContent', {'contents':[{'role':'user','parts':[{'text':text}]}],'generationConfig':{'maxOutputTokens':MAX_OUTPUT,'candidateCount':1}}
    if provider=='ollama':
        if model.endswith(':cloud') or 'cloud' in model.lower(): raise ValueError('Local-only model required')
        return 'http://127.0.0.1:11434/api/chat', {'model':model,'messages':messages,'stream':False,'options':{'num_ctx':16384,'num_predict':MAX_OUTPUT},'think':False}
    raise ValueError('Unknown provider')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def call(url, provider, key, body=None):
    req=urllib.request.Request(url,data=packed(body).encode('utf-8') if body is not None else None,headers=headers(provider,key))
    opener=urllib.request.build_opener(NoRedirect(), *([urllib.request.ProxyHandler({})] if provider=='ollama' else []))
    with opener.open(req,timeout=TIMEOUT) as r:
        raw=r.read(16*1024*1024+1)
        if len(raw)>16*1024*1024: raise ValueError('Response exceeds size cap')
        return parse_json(raw.decode('utf-8')), {k:r.headers.get(k) for k in ('x-request-id','request-id','x-goog-request-id') if r.headers.get(k)}


def extract(provider, obj):
    # No repair, stripping fences, feedback, or retry of substantive responses.
    if provider=='openai':
        texts=[p['text'] for m in obj.get('output',[]) if m.get('type')=='message' for p in m.get('content',[]) if p.get('type')=='output_text']
        return ''.join(texts), obj.get('status'), obj.get('model'), obj.get('usage'), obj.get('id'), obj.get('status')=='completed'
    if provider=='anthropic':
        return ''.join(p['text'] for p in obj.get('content',[]) if p.get('type')=='text'), obj.get('stop_reason'), obj.get('model'), obj.get('usage'), obj.get('id'), obj.get('stop_reason') in ('end_turn','stop_sequence')
    if provider=='gemini':
        c=obj.get('candidates',[]); c=c[0] if c else {}
        return ''.join(p['text'] for p in c.get('content',{}).get('parts',[]) if 'text' in p and not p.get('thought')), c.get('finishReason'), obj.get('modelVersion'), obj.get('usageMetadata'), obj.get('responseId'), c.get('finishReason')=='STOP'
    if provider=='ollama':
        return obj.get('message',{}).get('content',''), obj.get('done_reason'), obj.get('model'), {k:obj.get(k) for k in ('prompt_eval_count','eval_count','total_duration')}, None, obj.get('done') is True and obj.get('done_reason')=='stop'
    raise ValueError('Unknown provider')


def list_models(provider,key):
    obj,_=call(LIST[provider],provider,key)
    rows=obj.get('models',[]) if provider in ('gemini','ollama') else obj.get('data',[])
    if provider=='gemini': rows=[r for r in rows if 'generateContent' in r.get('supportedGenerationMethods',[])]
    ids=sorted(r.get('id',r.get('name','')).removeprefix('models/') for r in rows)
    return {'provider':provider,'models':ids,'more_pages':bool(obj.get('has_more') or obj.get('nextPageToken'))}


def local_info(model):
    tags,_=call(LIST['ollama'],'ollama','')
    matching=[r for r in tags.get('models',[]) if r.get('name')==model or r.get('model')==model]
    if len(matching)!=1 or not matching[0].get('digest') or not matching[0].get('size',0):
        raise ValueError('Exact installed local model with digest required')
    version,_=call('http://127.0.0.1:11434/api/version','ollama','')
    return {'model_metadata':matching[0],'runtime_version':version.get('version')}


def safe_error(exc):
    # Do not print or store provider error bodies, exception URLs or credentials.
    return {'type':type(exc).__name__, 'http_status':exc.code if isinstance(exc,urllib.error.HTTPError) else None}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--provider',choices=tuple(LIST),required=True)
    p.add_argument('--model'); p.add_argument('--list-models',action='store_true'); p.add_argument('--live',action='store_true'); p.add_argument('--out')
    a=p.parse_args(argv)
    if a.list_models and (a.model or a.out or a.live): p.error('--list-models must be used alone with --provider')
    if not a.list_models and (not a.model or not a.out): p.error('--model and --out are required for pilot')
    key=''
    if a.provider in KEYS and (a.live or a.list_models):
        key=os.environ.get(KEYS[a.provider]) or getpass.getpass(f'{KEYS[a.provider]} (hidden, not saved): ')
        if not key.strip(): p.error('Missing API key')
    if a.list_models:
        try: print(json.dumps(list_models(a.provider,key),indent=2)); return 0
        except (OSError,ValueError,KeyError,TypeError) as e: print(json.dumps(safe_error(e))); return 2
    case,plan=fixture(); schema=parse_json(SCHEMA.read_text(encoding='utf-8')); validator=make_validator(SCHEMA)
    requests={c:request_spec(a.provider,a.model,prompt(case,plan,schema,c)) for c in ('A','B')}
    # Refuse writes outside ignored development results and refuse overwrite.
    out=Path(a.out).resolve(); root=(ROOT/'results').resolve()
    if out.parent!=root or not out.name.startswith('local_step6_'): p.error('--out must be results/local_step6_<unique-name>')
    out.mkdir(parents=True,exist_ok=False)
    metadata={'purpose':'DEVELOPMENT_SMOKE_TEST_NOT_FORMAL_BENCHMARK','live':a.live,'provider':a.provider,'model_requested':a.model,'created_at_utc':utc(),'case_id':case['case_id'],'max_output_tokens':MAX_OUTPUT,'timeout_seconds':TIMEOUT,'retries':0,'schema_sha256':digest(packed(schema)),'local_model':None}
    if a.live and a.provider=='ollama':
        try: metadata['local_model']=local_info(a.model)
        except (OSError,ValueError,KeyError,TypeError) as e: write(out/'preflight_error.json',safe_error(e)); print(json.dumps(safe_error(e))); return 2
    write(out/'manifest.json',metadata)
    summary=[]
    for condition,(url,body) in requests.items():
        write(out/f'{condition}_request.json',{'url':url,'body':body,'body_sha256':digest(packed(body))})
        if not a.live: continue
        row={'condition':condition,'started_at_utc':utc(),'case_id':case['case_id'],'provider':a.provider,'model_requested':a.model}
        t=time.monotonic()
        try:
            raw,request_ids=call(url,a.provider,key,body)
            write(out/f'{condition}_raw.json',raw)
            txt,finish,model,usage,rid,complete=extract(a.provider,raw)
            row.update({'transport':'OK','finish':finish,'model_returned':model,'usage':usage,'response_id':rid,'request_ids':request_ids,'raw_text':txt,'complete':complete})
            if not complete: row['response_status']='NONCOMPLETE_GENERATION'
            else:
                try:
                    response=parse_json(txt); errors=response_errors(response,case['case_id'],validator)
                    row['response_status']='SCHEMA_INVALID' if errors else 'SCHEMA_VALID'; row['structural_errors']=errors
                    if not errors:
                        report=evaluate(case,response,plan,validator)
                        write(out/f'{condition}_verification.json',report); row['verification_status']=report['status']
                except (ValueError,TypeError) as e: row['response_status']='JSON_INVALID'
        except (OSError,ValueError,KeyError,TypeError) as e:
            row.update({'transport':'ERROR','error':safe_error(e)})
        row.update({'ended_at_utc':utc(),'latency_seconds':round(time.monotonic()-t,3)})
        write(out/f'{condition}_result.json',row)
        summary.append({k:v for k,v in row.items() if k not in ('raw_text','structural_errors')})
        # Fail closed on transport or adapter errors, not on bad model output.
        if row['transport']=='ERROR': break
    print(json.dumps({'purpose':metadata['purpose'],'live':a.live,'output':str(out),'requests_planned':2,'results':summary},indent=2))
    return 2 if any(r['transport']=='ERROR' for r in summary) else 0

if __name__=='__main__': raise SystemExit(main())
