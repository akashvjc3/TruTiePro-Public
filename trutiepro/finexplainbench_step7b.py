"""Bounded multi-scenario development pilot; not the formal benchmark."""
import argparse
from collections import Counter
import getpass
import json
import os
from pathlib import Path
import random
import time
from urllib.error import HTTPError
from . import finexplainbench_pilot as p
from .finexplainbench_dataset import COUNTS, make_case
from .finexplainbench_diagnostics import details
from .finexplainbench_step7a import RUNS, audit_one, read_text_input
from .claim_validation import load_json, parse_json, make_validator, response_errors
from .verification_step7b import evaluate, VERSION

SEED=761904
# 15 base scenarios, plus explicit gaps and boundary cases. Fixed before generation.
EXTRA=[('MISSING_TARGET',8),('MISSING_TARGET',5),('GL_MAPPING',5),('FX',5),('ONE_TO_MANY',10),('TRANSFORM',2),('TOLERANCE',3)]


def fixtures():
    rng=random.Random(SEED)
    schedule=[(s,1) for s in COUNTS]+EXTRA
    rng.shuffle(schedule)
    return [make_case(s,i,rng,'DEV7B-'+format(rng.getrandbits(64),'016x')) for s,i in schedule]


def replay(results, validator):
    rows=[]
    for provider,(folder,model) in RUNS.items():
        for condition in ('A','B'):
            directory=Path(results)/folder
            audited=audit_one(directory,provider,model,condition,validator)
            request=load_json(directory/f'{condition}_request.json')
            result=load_json(directory/f'{condition}_result.json')
            payload=parse_json(read_text_input(provider,request['body']).splitlines()[-1])
            report=evaluate(payload['case'],parse_json(result['raw_text']),payload['assessment_plan'],validator)
            rows.append({'provider':provider,'condition':condition,'original_status':audited['original_status'],'candidate_status':report['status'],'report':report})
    return {'purpose':'DEVELOPMENT_POLICY_REPLAY_NOT_ACCURACY','responses':len(rows),'original_status_counts':dict(Counter(r['original_status'] for r in rows)),'candidate_status_counts':dict(Counter(r['candidate_status'] for r in rows)), 'independent_review_complete':False,'rows':rows}


def run(provider, model, out, live, key='', call=None):
    call=call or p.call
    validator=make_validator(p.SCHEMA); cases=fixtures()
    if model!=RUNS[provider][1]: raise ValueError('Use the preselected development model')
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    manifest={'purpose':'MULTI_SCENARIO_DEVELOPMENT_ONLY','created_at_utc':p.utc(),'seed':SEED,'provider':provider,'model':model,'live':live,'case_count':len(cases),'requests_planned':2*len(cases),'policy':VERSION,'schema_sha256':p.digest(p.packed(validator.schema)),'retries':0,'local_model':p.local_info(model) if live and provider=='ollama' else None}
    p.write(out/'manifest.json',manifest)
    # Labels are local and never included in the request. No formal dataset is read.
    p.write(out/'development_reference.json',[{'case_id':c['case_id'],'reference':r,'index':i} for c,_,r,i in cases])
    results=[]
    for n,(case,plan,_,_) in enumerate(cases):
        # Alternating A/B order, same per-case order across providers.
        for condition in ('A','B') if n%2==0 else ('B','A'):
            stem=case['case_id']+'_'+condition
            url,body=p.request_spec(provider,model,p.prompt(case,plan,validator.schema,condition))
            p.write(out/f'{stem}_request.json',{'url':url,'body':body,'body_sha256':p.digest(p.packed(body))})
            if not live: continue
            row={'case_id':case['case_id'],'condition':condition,'provider':provider,'model_requested':model,'started_at_utc':p.utc()}; start=time.monotonic()
            try:
                raw, request_ids=call(url,provider,key,body)
                p.write(out/f'{stem}_raw.json',raw)
                txt,finish,returned,usage,rid,done=p.extract(provider,raw)
                row.update(transport='OK',finish=finish,model_returned=returned,usage=usage,response_id=rid,request_ids=request_ids,complete=done,raw_text=txt)
                if not done: row['response_status']='NONCOMPLETE_GENERATION'
                else:
                    try: response=parse_json(txt)
                    except (ValueError,TypeError): row['response_status']='JSON_INVALID'
                    else:
                        errors=response_errors(response,case['case_id'],validator)
                        row['response_status']='SCHEMA_INVALID' if errors else 'SCHEMA_VALID'
                        row['structural_errors']=errors
                        if not errors:
                            report=evaluate(case,response,plan,validator)
                            p.write(out/f'{stem}_verification.json',report)
                            row.update(verification_status=report['status'],strict_status=report['strict_status'])
            except (OSError,ValueError,TypeError,KeyError) as e:
                row['transport']=row.get('transport','ERROR'); row['response_status']='PROCESSING_ERROR' if row['transport']=='OK' else 'TRANSPORT_ERROR'; row['error']=p.safe_error(e)
                if isinstance(e,HTTPError): row['error'].update(details(e,key))
            row.update(ended_at_utc=p.utc(),latency_seconds=round(time.monotonic()-start,3))
            p.write(out/f'{stem}_result.json',row)
            results.append(row)
            print(json.dumps({k:v for k,v in row.items() if k not in ('raw_text','structural_errors')},ensure_ascii=False),flush=True)
            if row['transport']=='ERROR' or row.get('response_status')=='PROCESSING_ERROR' or row.get('model_returned')!=model:
                break
        else: continue
        break
    summary={'purpose':manifest['purpose'],'provider':provider,'live':live,'planned':manifest['requests_planned'],'attempted':len(results),'transport_ok':sum(r['transport']=='OK' for r in results),'returned_model_matches':sum(r.get('model_returned')==model for r in results), 'processing_errors':sum(r.get('response_status')=='PROCESSING_ERROR' for r in results),'response_status_counts':dict(Counter(r.get('response_status','TRANSPORT_ERROR') for r in results)),'candidate_status_counts':dict(Counter(r.get('verification_status','NOT_EVALUATED') for r in results)),'strict_status_counts':dict(Counter(r.get('strict_status','NOT_EVALUATED') for r in results)),'independent_review_complete':False}
    p.write(out/'summary.json',summary)
    return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider',choices=tuple(RUNS)); parser.add_argument('--replay',action='store_true'); parser.add_argument('--live',action='store_true'); parser.add_argument('--out',required=True)
    a=parser.parse_args(argv)
    if a.replay == bool(a.provider) or (a.replay and a.live): parser.error('Select replay or one provider; replay is offline')
    out=Path(a.out).resolve()
    if out.parent!=(p.ROOT/'results').resolve() or not out.name.startswith('local_step7b_'): parser.error('Use results/local_step7b_<unique-name>')
    if out.exists(): parser.error('Output already exists; choose a new name')
    if a.replay:
        report=replay(p.ROOT/'results',make_validator(p.SCHEMA)); out.mkdir(parents=True,exist_ok=False); p.write(out/'replay.json',report); print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2)); return 0
    key=''
    if a.live and a.provider in p.KEYS:
        key=os.environ.get(p.KEYS[a.provider]) or getpass.getpass(p.KEYS[a.provider]+' (hidden, not saved): ')
        if not key.strip(): parser.error('Missing API key')
    report=run(a.provider,RUNS[a.provider][1],out,a.live,key); print(json.dumps(report,indent=2)); return 0 if not a.live or (report['transport_ok']==report['planned']==report['returned_model_matches'] and not report['processing_errors']) else 2

if __name__=='__main__': raise SystemExit(main())
