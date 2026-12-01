"""Development-only execution journal with a monetary estimate gate; formal execution blocked."""
import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import getpass
import json
import os
from pathlib import Path
import time
from . import finexplainbench_pilot as p
from . import finexplainbench_step7c2 as s
from .claim_validation import load_json, parse_json, make_validator, response_errors
from .verification_step7b import evaluate, VERSION

PURPOSE='DEVELOPMENT_JOURNAL_NOT_FORMAL_BENCHMARK'
# USD per million tokens, standard short-context text, planning rates as of Dec 1, 2026.
# Input reservation assumes the highest listed cache-write rate. No invoice guarantee.
RATES={'openai':('2','10','0.10','2.50','5'), 'anthropic':('2','10','0.10','2.50','4'), 'gemini':('4','20','4','4','4'), 'ollama':('0','0','0','0','0')}
INPUT_RESERVE=8192  # estimated allowance, not a tokenizer-enforced upper bound
M=Decimal(1000000)
ACCEPTED={'ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP'}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def money(x):
    try: d=Decimal(str(x))
    except (InvalidOperation, ValueError): raise ValueError('Invalid USD amount') from None
    require(d.is_finite() and d>=0,'USD amount must be finite and nonnegative'); return d

def nt(x):
    require(type(x) is int and x>=0,'Missing or invalid token usage'); return x

def reserve(provider):
    a,b,c,d,e=map(Decimal,RATES[provider]); return (INPUT_RESERVE*max(a,c,d,e)+p.MAX_OUTPUT*b)/M

def cost(provider,u):
    """Conservative where TTL details are unknown; reasoning already included for OpenAI/Claude."""
    if provider=='ollama': return Decimal(0)
    require(isinstance(u,dict),'Missing provider usage')
    a,b,c,d,e=map(Decimal,RATES[provider]);
    if provider=='openai':
        inp=nt(u['input_tokens']); out=nt(u['output_tokens']); details=u.get('input_tokens_details') or {}
        hits=nt(details.get('cached_tokens',0)); writes=nt(details.get('cache_write_tokens',0)); ttl=details.get('cache_write_tokens_details') or {}
        w30=nt(ttl.get('ttl_30m_tokens',0)); w12=nt(ttl.get('ttl_12h_tokens',0)); require(hits+writes<=inp and w30+w12<=writes,'Inconsistent cache usage')
        return ((inp-hits-writes)*a+hits*c+w30*d+(writes-w30)*e+out*b)/M
    if provider=='anthropic':
        inp=nt(u['input_tokens']); out=nt(u['output_tokens']); hits=nt(u.get('cache_read_input_tokens',0)); writes=nt(u.get('cache_creation_input_tokens',0)); ttl=u.get('cache_creation') or {}
        w5=nt(ttl.get('ephemeral_5m_input_tokens',0)); w60=nt(ttl.get('ephemeral_1h_input_tokens',0)); require(w5+w60<=writes,'Inconsistent cache usage')
        require(u.get('speed','standard')=='standard' and u.get('service_tier','standard')=='standard' and u.get('inference_geo','global')=='global','Nonstandard Claude service')
        return (inp*a+hits*c+w5*d+(writes-w5)*e+out*b)/M
    if provider=='gemini':
        inp=nt(u['promptTokenCount']); out=nt(u.get('candidatesTokenCount',0)); thought=nt(u.get('thoughtsTokenCount',0)); total=nt(u['totalTokenCount'])
        require(u.get('serviceTier','standard')=='standard','Nonstandard Gemini service')
        # Charge cached tokens at full input rate; unclassified extra tokens at output rate.
        return (inp*a+max(out+thought,total-inp)*b)/M
    raise ValueError('Unknown provider')

def preflight(dataset,archive,out):
    jobs,_,_,binding=s.schedule(dataset); archive=Path(archive); old=load_json(archive/'manifest.json')
    require(old['purpose']==s.PURPOSE and old['mode']=='SCHEDULE_ONLY' and old['formal_run_authorized'] is False,'Not a draft schedule-only archive')
    require(load_json(archive/'schedule.json')==jobs,'Schedule differs')
    previous=old['bindings']; require({k:v for k,v in binding.items() if k!='source_hashes'}=={k:v for k,v in previous.items() if k!='source_hashes'},'Schedule bindings differ')
    require(all(binding['source_hashes'].get(k)==v for k,v in previous['source_hashes'].items()),'Previously scheduled source changed')
    report={'purpose':'FORMAL_PREFLIGHT_OFFLINE_ONLY','status':'PASS','planned':len(jobs),'unique_jobs':len({j['job_id'] for j in jobs}),'new_source_files':sorted(set(binding['source_hashes'])-set(previous['source_hashes'])),'formal_run_authorized':False,'actual_api_requests':0,'schedule_sha256':binding['schedule_sha256']}
    out=Path(out); out.mkdir(parents=True,exist_ok=False); s.durable_write(out/'summary.json',report); return report

def development_plan(provider):
    case,plan=p.fixture(); v=make_validator(p.SCHEMA); model=s.MODELS[provider]; jobs=[]
    for cond in ('A','B'):
        url,body=p.request_spec(provider,model,p.prompt(case,plan,v.schema,cond))
        jobs.append({'job_id':provider+'_'+case['case_id']+'_'+cond,'provider':provider,'model':model,'case_id':case['case_id'],'condition':cond,'url':url,'body_sha256':p.digest(p.packed(body))})
    return jobs,case,plan,v

def mock_call(job,body):
    raw=s.simulate_raw(job,body); provider=job['provider']
    if provider=='openai': raw['usage']={'input_tokens':3700,'output_tokens':200}
    elif provider=='anthropic': raw['usage']={'input_tokens':6500,'output_tokens':400}
    elif provider=='gemini': raw['usageMetadata']={'promptTokenCount':4100,'candidatesTokenCount':200,'totalTokenCount':4300}
    else: raw.update(prompt_eval_count=3800,eval_count=200)
    return raw,{}

def execute_job(job,case,plan,v,directory,mode,transport):
    provider=job['provider']; url,body=p.request_spec(provider,job['model'],p.prompt(case,plan,v.schema,job['condition']))
    require(url==job['url'] and p.digest(p.packed(body))==job['body_sha256'],'Request hash mismatch')
    directory.mkdir(exist_ok=False); s.durable_write(directory/'request.json',{'url':url,'body':body,'body_sha256':job['body_sha256']})
    intent={'job_id':job['job_id'],'mode':mode,'started_at_utc':p.utc(),'reserved_usd':str(reserve(provider))}; s.durable_write(directory/'intent.json',intent); start=time.monotonic()
    row={'job_id':job['job_id'],'provider':provider,'condition':job['condition'],'mode':mode,'started_at_utc':intent['started_at_utc']}
    try:
        raw,request_ids=transport(job,body); s.durable_write(directory/'raw.json',raw)
        txt,finish,model,usage,rid,done=p.extract(provider,raw)
        row.update(transport='OK',finish=finish,model_returned=model,usage=usage,response_id=rid,request_ids=request_ids,raw_text=txt,complete=done)
        require(model==job['model'],'Returned model differs')
        require(raw.get('service_tier') in (None,'standard','default'),'Nonstandard service tier')
        charge=cost(provider,usage); row['estimated_usd']=str(charge)
        if not done: status='NONCOMPLETE_GENERATION'
        else:
            try: response=parse_json(txt)
            except (ValueError,TypeError): status='JSON_INVALID'
            else:
                errors=response_errors(response,case['case_id'],v); row['structural_errors']=errors; status='SCHEMA_INVALID' if errors else 'SCHEMA_VALID'
                if not errors:
                    report=evaluate(case,response,plan,v); s.durable_write(directory/'verification.json',report); row['verification_status']=report['status']
        row.update(response_status=status,reserve_exceeded=charge>reserve(provider),ended_at_utc=p.utc(),latency_seconds=round(time.monotonic()-start,3))
        s.durable_write(directory/'result.json',row)
        s.durable_write(directory/'complete.json',{'job_id':job['job_id'],'sha256':{f.name:s.file_sha(f) for f in directory.iterdir()}})
        return row
    except Exception as exc:
        # Do not preserve exception strings or provider error bodies; they may contain credentials.
        # An uncertain job never receives a completion marker and blocks subsequent resume.
        s.durable_write(directory/'error.json',{'job_id':job['job_id'],'error':p.safe_error(exc),'ended_at_utc':p.utc(),'state':'UNCERTAIN_NO_AUTOMATIC_RESUBMISSION'})
        raise ValueError('Execution halted; preserve incomplete journal and reconcile provider usage: '+job['job_id']) from None

def completed(directory,job,mode):
    require((directory/'complete.json').is_file(),'Uncertain job; no automatic resubmission')
    marker=load_json(directory/'complete.json'); required={'request.json','intent.json','raw.json','result.json'}
    require(marker['job_id']==job['job_id'] and set(marker['sha256']) in (required,required|{'verification.json'}),'Invalid archive marker')
    require({f.name for f in directory.iterdir()}==set(marker['sha256'])|{'complete.json'},'Unexpected archive files')
    require(all(s.file_sha(directory/k)==h for k,h in marker['sha256'].items()),'Archive hash mismatch')
    req=load_json(directory/'request.json'); row=load_json(directory/'result.json'); intent=load_json(directory/'intent.json')
    require(req['url']==job['url'] and req['body_sha256']==job['body_sha256']==p.digest(p.packed(req['body'])),'Archived request differs')
    require(row['job_id']==intent['job_id']==job['job_id'] and row['mode']==intent['mode']==mode and row['model_returned']==job['model'],'Archive identity mismatch')
    require(money(row['estimated_usd'])==cost(job['provider'],row['usage']),'Estimated charge differs')
    return row

def run(provider,out,budget,mode='SIMULATION',resume=False,max_new=2,key='',transport=None):
    require(mode in ('SIMULATION','LIVE_DEVELOPMENT'),'Formal execution not implemented')
    require(1<=max_new<=2,'At most two new development jobs')
    budget=money(budget); require(budget<=1,'Development budget limited to $1 per journal')
    require(provider=='ollama' or budget>0,'Cloud budget must be positive')
    jobs,case,plan,v=development_plan(provider); out=Path(out)
    local=p.local_info(s.MODELS[provider]) if mode=='LIVE_DEVELOPMENT' and provider=='ollama' else None
    manifest={'purpose':PURPOSE,'mode':mode,'provider':provider,'budget_usd':str(budget),'formal_run_authorized':False,'jobs':jobs,'policy':VERSION,'rates':RATES[provider], 'local_model':local,'source_hashes':{f.name:s.file_sha(f) for f in sorted((p.ROOT/'trutiepro').glob('*.py'))},'input_reserve_tokens':INPUT_RESERVE,'max_output_tokens':p.MAX_OUTPUT}
    # JSON round trip normalizes the rate tuple for resume comparison.
    manifest=json.loads(json.dumps(manifest))
    if not resume:
        out.mkdir(parents=True,exist_ok=False); s.durable_write(out/'manifest.json',manifest); (out/'jobs').mkdir()
    else: require(load_json(out/'manifest.json')==manifest,'Journal configuration changed')
    lock=out/'execution.lock'; lock.mkdir(exist_ok=False)
    try:
        require({x.name for x in (out/'jobs').iterdir()}<={j['job_id'] for j in jobs},'Unexpected job directory')
        done={j['job_id']:completed(out/'jobs'/j['job_id'],j,mode) for j in jobs if (out/'jobs'/j['job_id']).exists()}
        skipped=len(done); spent=sum((money(r['estimated_usd']) for r in done.values()),Decimal(0)); new=0; reason='COMPLETE'
        if transport is None:
            transport=mock_call if mode=='SIMULATION' else lambda j,b:p.call(j['url'],provider,key,b)
        for job in jobs:
            if job['job_id'] in done: continue
            if any(r['reserve_exceeded'] for r in done.values()): reason='RESERVE_EXCEEDED'; break
            if new>=max_new: reason='MAX_NEW'; break
            if spent+reserve(provider)>budget: reason='BUDGET_GATE'; break
            if local is not None: require(p.local_info(s.MODELS[provider])==local,'Local model metadata changed')
            row=execute_job(job,case,plan,v,out/'jobs'/job['job_id'],mode,transport); done[job['job_id']]=row; new+=1; spent+=money(row['estimated_usd'])
            if row['reserve_exceeded']: reason='RESERVE_EXCEEDED'; break
        report={'purpose':PURPOSE,'mode':mode,'provider':provider,'status':reason,'planned':2,'completed':len(done),'new':new,'skipped':skipped,'estimated_usd':str(spent),'budget_usd':str(budget),'reservation_per_request_usd':str(reserve(provider)),'actual_generation_requests_this_invocation':new if mode=='LIVE_DEVELOPMENT' else 0,'response_status_counts':dict(Counter(r['response_status'] for r in done.values())),'formal_run_authorized':False}
        s.durable_write(out/f'summary_{len(list(out.glob("summary_*.json")))+1:03d}.json',report); return report
    finally: lock.rmdir()

def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__); a.add_argument('--out',required=True); a.add_argument('--preflight',action='store_true'); a.add_argument('--dataset',default='benchmarks/datasets/finexplainbench_draft_v1'); a.add_argument('--schedule',default='results/local_step7c2_schedule'); a.add_argument('--provider',choices=tuple(s.MODELS)); a.add_argument('--simulate',action='store_true'); a.add_argument('--live',action='store_true'); a.add_argument('--resume',action='store_true'); a.add_argument('--budget-usd'); a.add_argument('--max-new',type=int,default=2); args=a.parse_args(argv)
    out=Path(args.out).resolve(); require(out.parent==(p.ROOT/'results').resolve() and out.name.startswith('local_step7c4_'),'Use results/local_step7c4_<name>')
    if args.preflight:
        if args.provider or args.simulate or args.live or args.resume or args.budget_usd is not None: a.error('Preflight is offline and separate')
        result=preflight(args.dataset,args.schedule,out)
    else:
        if not args.provider or args.simulate==args.live or args.budget_usd is None: a.error('Provide provider, explicit budget, and exactly one of --simulate or --live (development only)')
        key=''
        if args.live and args.provider in p.KEYS:
            key=os.environ.get(p.KEYS[args.provider]) or getpass.getpass(p.KEYS[args.provider]+' (hidden, not saved): ')
            require(bool(key.strip()),'Missing API key')
        result=run(args.provider,out,args.budget_usd,'LIVE_DEVELOPMENT' if args.live else 'SIMULATION',args.resume,args.max_new,key)
    print(json.dumps(result,indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())
