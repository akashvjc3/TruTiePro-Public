"""Draft formal schedule and resumable journal simulation. No live execution is authorized."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from . import finexplainbench_pilot as p
from .claim_validation import load_json, parse_json, make_validator, response_errors
from .verification_step7b import evaluate, VERSION
from .finexplainbench_step7a import RUNS

PURPOSE='DRAFT_FORMAL_RUNNER_OFFLINE_ONLY'
INPUTS=('model_inputs/cases.jsonl','model_inputs/assessment_plans.jsonl')
CASE_FIELDS={'case_id','source','target','policy','match_groups','reference_rules','account_mappings','fx_rates','fx_policies','settlement_terms','transformation_rules','operational_events'}
MODELS={provider:model for provider,(_,model) in RUNS.items()}

def sha(data): return hashlib.sha256(data).hexdigest()
def file_sha(path): return sha(Path(path).read_bytes())
def require(ok,message):
    if not ok: raise ValueError(message)

def inputs(root):
    """Only two model-input files and their manifest. Never open restricted labels."""
    root=Path(root); m=load_json(root/'manifest.json')
    require(m['case_count']==1000 and m['synthetic'] is True,'Expected 1000 synthetic cases')
    tables=[]
    for rel in INPUTS:
        data=(root/rel).read_bytes(); require(sha(data)==m['sha256'][rel],'Input checksum mismatch: '+rel)
        rows=[parse_json(x) for x in data.decode('utf-8').splitlines()]
        require(len(rows)==1000,'Unexpected input row count')
        ids=[r['case_id'] for r in rows]
        require(len(set(ids))==1000 and all(re.fullmatch(r'FEB-[0-9a-f]{16}',i) for i in ids),'Invalid or duplicate case ID')
        tables.append({r['case_id']:r for r in rows})
    cases,plans=tables
    require(set(cases)==set(plans),'Case/plan IDs differ')
    for cid,c in cases.items():
        require(set(c)<=CASE_FIELDS and {'case_id','source','target','policy','match_groups'}<=set(c),'Unexpected case fields')
        plan=plans[cid]; require(set(plan)=={'case_id','checks'} and all(set(x)=={'family','source_ids','target_ids'} for x in plan['checks']),'Unexpected plan fields')
    return cases,plans,{k:m['sha256'][k] for k in INPUTS}

def schedule(dataset):
    cases,plans,hashes=inputs(dataset); schema=make_validator(p.SCHEMA).schema
    jobs=[]
    for provider,model in MODELS.items():
        for i,cid in enumerate(cases):
            for cond in ('A','B') if i%2==0 else ('B','A'):
                url,body=p.request_spec(provider,model,p.prompt(cases[cid],plans[cid],schema,cond))
                jobs.append({'job_id':provider+'_'+cid+'_'+cond,'provider':provider,'model':model,'case_id':cid,'condition':cond,'url':url,'body_sha256':p.digest(p.packed(body))})
    require(len(jobs)==8000 and len({x['job_id'] for x in jobs})==8000,'Invalid schedule')
    bindings={'input_hashes':hashes,'schema_sha256':file_sha(p.SCHEMA),'prompt_hashes':{f.name:file_sha(f) for f in sorted(p.PROMPTS.glob('STEP6_*.txt'))},'source_hashes':{f.name:file_sha(f) for f in sorted((p.ROOT/'trutiepro').glob('*.py'))},'model_ids':MODELS,'policy':VERSION,'python_version':sys.version.split()[0],'timeout_seconds':p.TIMEOUT,'max_output_tokens':p.MAX_OUTPUT,'retries':0,'schedule_sha256':p.digest(p.packed(jobs))}
    return jobs,cases,plans,bindings

def durable_write(path,obj):
    # Exclusive creation. Partial files after interruption remain evidence, never overwritten.
    with Path(path).open('x',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n'); f.flush(); os.fsync(f.fileno())

def simulate_raw(job,body):
    """Deliberately malformed mock text. No financial truth claim, no network."""
    model=job['model']; provider=job['provider']; text='NOT_A_REAL_MODEL_RESPONSE'
    if provider=='openai': return {'model':model,'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':text}]}]}
    if provider=='anthropic': return {'model':model,'stop_reason':'end_turn','content':[{'type':'text','text':text}]}
    if provider=='gemini': return {'modelVersion':model,'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':text}]}}]}
    return {'model':model,'done':True,'done_reason':'stop','message':{'content':text}}

def execute_mock(job,cases,plans,v,directory,produce=simulate_raw):
    case=cases[job['case_id']]; plan=plans[job['case_id']]
    url,body=p.request_spec(job['provider'],job['model'],p.prompt(case,plan,v.schema,job['condition']))
    require(url==job['url'] and p.digest(p.packed(body))==job['body_sha256'],'Request differs from schedule')
    directory.mkdir(exist_ok=False)
    durable_write(directory/'request.json',{'url':url,'body':body,'body_sha256':job['body_sha256']})
    durable_write(directory/'intent.json',{'job_id':job['job_id'],'simulation':True,'started_at_utc':p.utc()})
    t=time.monotonic(); raw=produce(job,body); durable_write(directory/'raw.json',raw)
    txt,finish,returned,usage,rid,done=p.extract(job['provider'],raw)
    row={'job_id':job['job_id'],'simulation':True,'model_returned':returned,'finish':finish,'usage':usage,'response_id':rid,'raw_text':txt,'complete':done}
    require(returned==job['model'],'Unexpected model identity')
    if not done: status='NONCOMPLETE_GENERATION'
    else:
        try: response=parse_json(txt)
        except (ValueError,TypeError): status='JSON_INVALID'
        else:
            errors=response_errors(response,case['case_id'],v); row['structural_errors']=errors
            status='SCHEMA_INVALID' if errors else 'SCHEMA_VALID'
            if not errors:
                report=evaluate(case,response,plan,v); durable_write(directory/'verification.json',report); row['verification_status']=report['status']
    row.update(response_status=status,ended_at_utc=p.utc(),latency_seconds=round(time.monotonic()-t,3))
    durable_write(directory/'result.json',row)
    files={f.name:file_sha(f) for f in directory.glob('*.json')}
    durable_write(directory/'complete.json',{'job_id':job['job_id'],'sha256':files})
    return row

def check_completed(directory,job):
    marker=directory/'complete.json'
    require(marker.is_file(),'Uncertain/interrupted job; no automatic resubmission: '+job['job_id'])
    m=load_json(marker); require(m['job_id']==job['job_id'],'Completion ID mismatch')
    required={'request.json','intent.json','raw.json','result.json'}
    require(set(m['sha256']) in (required,required|{'verification.json'}),'Unexpected archive file set')
    require({f.name for f in directory.iterdir()}==set(m['sha256'])|{'complete.json'},'Archive file set changed')
    for k,h in m['sha256'].items(): require(file_sha(directory/k)==h,'Archive hash mismatch: '+job['job_id']+'/'+k)
    req=load_json(directory/'request.json'); require(req['url']==job['url'] and req['body_sha256']==job['body_sha256']==p.digest(p.packed(req['body'])),'Archived request differs')
    row=load_json(directory/'result.json'); require(row['job_id']==job['job_id'] and row['simulation'] is True,'Result identity mismatch')
    return row

def run(dataset,out,simulate=False,resume=False,max_new=None):
    jobs,cases,plans,bindings=schedule(dataset); out=Path(out)
    selected=[j for provider in MODELS for j in [x for x in jobs if x['provider']==provider][:2]] if simulate else []
    manifest={'purpose':PURPOSE,'mode':'SIMULATION' if simulate else 'SCHEDULE_ONLY','formal_run_authorized':False,'distinct_cases':1000,'planned':8000,'simulation_job_ids':[j['job_id'] for j in selected],'bindings':bindings}
    if not resume:
        out.mkdir(parents=True,exist_ok=False); durable_write(out/'manifest.json',manifest); durable_write(out/'schedule.json',jobs); (out/'jobs').mkdir()
    else:
        require(simulate,'Resume is only for simulation'); require(load_json(out/'manifest.json')==manifest and load_json(out/'schedule.json')==jobs,'Manifest/schedule differs; resume blocked')
    lock=out/'execution.lock'; lock.mkdir(exist_ok=False)
    try:
        require({d.name for d in (out/'jobs').iterdir()}<={j['job_id'] for j in selected},'Unexpected job directories')
        done={j['job_id']:check_completed(out/'jobs'/j['job_id'],j) for j in selected if (out/'jobs'/j['job_id']).exists()}
        skipped=len(done); new=0; v=make_validator(p.SCHEMA)
        for j in selected:
            if j['job_id'] in done: continue
            if max_new is not None and new>=max_new: break
            done[j['job_id']]=execute_mock(j,cases,plans,v,out/'jobs'/j['job_id']); new+=1
        report={'purpose':PURPOSE,'status':'PASS','formal_run_authorized':False,'distinct_cases':1000,'planned':8000,'by_provider':dict(Counter(j['provider'] for j in jobs)),'simulation_planned':len(selected),'simulation_completed':len(done),'simulation_new':new,'simulation_skipped':skipped,'actual_api_requests':0,'simulation_status_counts':dict(Counter(r['response_status'] for r in done.values()))}
        # Each invocation writes a new summary, never rewrites previous evidence.
        index=len(list(out.glob('summary_*.json')))+1; durable_write(out/f'summary_{index:03d}.json',report); return report
    finally: lock.rmdir()

def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__); a.add_argument('--dataset',default='benchmarks/datasets/finexplainbench_draft_v1'); a.add_argument('--out',required=True); a.add_argument('--simulate',action='store_true'); a.add_argument('--resume',action='store_true'); a.add_argument('--max-new',type=int); args=a.parse_args(argv)
    out=Path(args.out).resolve()
    if out.parent!=(p.ROOT/'results').resolve() or not out.name.startswith('local_step7c2_'): a.error('Use results/local_step7c2_<name>')
    if (args.resume or args.max_new is not None) and not args.simulate: a.error('Resume/max-new require simulation')
    if args.max_new is not None and not 1<=args.max_new<=8: a.error('max-new must be 1 to 8')
    try: print(json.dumps(run(args.dataset,out,args.simulate,args.resume,args.max_new),indent=2)); return 0
    except (OSError,ValueError,KeyError,TypeError) as e: a.exit(2,'Preflight/simulation blocked: '+str(e)+'\n')

if __name__=='__main__': raise SystemExit(main())
