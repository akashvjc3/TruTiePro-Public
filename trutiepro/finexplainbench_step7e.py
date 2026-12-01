"""Amended 500-case benchmark: freeze before generation, human review after generation."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import getpass
from importlib.metadata import version
import json
import os
from pathlib import Path
import random
import subprocess
from . import finexplainbench_pilot as p
from . import finexplainbench_step7c2 as s
from . import finexplainbench_step7c4 as c
from . import finexplainbench_step7d as d
from .claim_validation import load_json, make_validator

PURPOSE='500_CASE_SYNTHETIC_BENCHMARK_PENDING_INDEPENDENT_REVIEW'
MODE='LIVE_BENCHMARK_PENDING_REVIEW'
BUDGETS={'openai':'17.50','anthropic':'25.00','gemini':'27.50','ollama':'0'}
CASE_SEED=20261203
REFERENCE_SEED=20261204
PILOT_SEED=20261205
FORMAL_REVIEW_SEED=20261206
ACCEPTED=c.ACCEPTED
DATASET=p.ROOT/d.DATASET
RESULTS=p.ROOT/'results'
CANDIDATE=RESULTS/'local_step7e_prepare'
FREEZE=RESULTS/'local_step7e_freeze'
RUN=RESULTS/'local_step8_benchmark'


def normalized(obj): return json.loads(json.dumps(obj,allow_nan=False))
def require(ok,msg): c.require(ok,msg)

def select_cases(index):
    """Choose exactly half each scenario, without inspecting reference answers or model outputs."""
    groups=defaultdict(list)
    for cid,row in index.items(): groups[row['primary_scenario']].append(cid)
    require(len(index)==1000 and len(groups)==15 and all(len(v)%2==0 for v in groups.values()),'Unexpected corpus distribution')
    rng=random.Random(CASE_SEED); rr=random.Random(REFERENCE_SEED)
    selected=[]; references=[]; distribution={}
    for scenario,ids in sorted(groups.items()):
        chosen=sorted(rng.sample(sorted(ids),len(ids)//2)); selected.extend(chosen)
        references.extend(rr.sample(chosen,8)); distribution[scenario]=len(chosen)
    require(len(set(selected))==500 and len(set(references))==120,'Invalid sample inventory')
    return sorted(selected),sorted(references),distribution


def select_pilot(rows):
    require(len(rows)==176,'Unexpected pilot population')
    keys={(r['provider'],r['case_id'],r['condition']):r for r in rows}
    require(len(keys)==176,'Duplicate pilot IDs')
    target=sorted(k for k,r in keys.items() if r['comparison'] and r['comparison']['draft_content_exact'] and r['candidate_status'] not in ACCEPTED)
    require(len(target)==16,'Prior pilot discrepancy count differs; inspect before selection')
    other=random.Random(PILOT_SEED).sample(sorted(set(keys)-set(target)),16)
    return [{'provider':k[0],'case_id':k[1],'condition':k[2],'selection':'TARGETED' if k in target else 'RANDOM_REMAINDER'} for k in sorted(target+other)]


def select_formal(jobs,index,outcomes):
    """200 normal completions; 16 possible strata, probability weights; 40 overlapping labels."""
    ids={j['job_id'] for j in jobs}
    require(len(ids)==len(jobs) and set(outcomes)==ids,'Missing or duplicate job outcomes')
    strata=defaultdict(list); rng=random.Random(FORMAL_REVIEW_SEED)
    for j in jobs:
        val=outcomes[j['job_id']]; require(val is None or type(val) is bool,'Invalid outcome')
        if val is not None: strata[(j['provider'],j['condition'],val)].append(j)
    keys=sorted(strata); total=sum(map(len,strata.values())); target=min(200,total)
    counts={k:1 for k in keys}; left=target-len(keys); cap=total-len(keys)
    require(left>=0,'Too many strata')
    if left:
        for k in keys: counts[k]+=left*(len(strata[k])-1)//cap
        ranked=sorted(keys,key=lambda k:(-(left*(len(strata[k])-1)%cap),k))
        for k in ranked[:target-sum(counts.values())]: counts[k]+=1
    items=[]
    for k in keys:
        pop=sorted(strata[k],key=lambda x:x['job_id']); n=counts[k]
        for j in rng.sample(pop,n):
            items.append({'job_id':j['job_id'],'provider':k[0],'condition':k[1],'accepted':k[2],'scenario':index[j['case_id']]['primary_scenario'],'population':len(pop),'sample_count':n,'weight_numerator':len(pop),'weight_denominator':n})
    second=set(rng.sample(sorted(x['job_id'] for x in items),min(40,target)))
    for x in items: x['second_review']=x['job_id'] in second
    return {'completed_population':total,'not_completed':len(jobs)-total,'items':items,'scenario_counts':dict(Counter(x['scenario'] for x in items))}


def review_design():
    return {'review_timing':'AFTER_BENCHMARK_BEFORE_INDEPENDENT_CLAIMS_OR_PUBLICATION','independent_review_complete':False,'reference_items':120,'development_items':32,'formal_items':200,'secondary_formal_items':40,'total_assignments':392,'reference_selection':'8 randomly selected cases from each of 15 executed scenario strata; weights N_h/8','development_selection':'All 16 prior draft-exact nonaccepted outputs plus 16 random remaining outputs; diagnostic only','formal_selection':'200 normally completed outputs including malformed, stratified by provider, prompt and acceptance; one per nonempty stratum then residual capacity proportional largest remainder; weights N_h/n_h; 40 random overlap, no replacement; if fewer review all available','scenario_coverage':'Report realized formal scenario coverage; any additional targeted reviews separately, not substituted into probability sample','seeds':{'cases':CASE_SEED,'references':REFERENCE_SEED,'pilot':PILOT_SEED,'formal':FORMAL_REVIEW_SEED},'disagreements':'Record genuine labels, reviewer qualifications, conflicts, dates and adjudication; unresolved separate; no retrospective edits to original frozen artifacts. Corrections are separately versioned sensitivity analyses.'}


def bindings(dataset):
    return {'dataset_manifest_sha256':s.file_sha(Path(dataset)/'manifest.json'),
            'source_hashes':{f.name:s.file_sha(f) for f in sorted((p.ROOT/'trutiepro').glob('*.py'))},
            'protocol_hashes':{f.name:s.file_sha(f) for f in sorted((p.ROOT/'benchmarks/protocol').iterdir()) if f.is_file()},
            'prompt_hashes':{f.name:s.file_sha(f) for f in sorted(p.PROMPTS.glob('STEP6_*.txt'))},
            'runtime':{'python':os.sys.version.split()[0],**{x:version(x) for x in ('jsonschema','referencing','jsonschema-specifications','attrs','rpds-py')}},
            'rates':normalized(c.RATES),'input_reserve':c.INPUT_RESERVE,'max_output':p.MAX_OUTPUT,'timeout':p.TIMEOUT,'anthropic_version':p.ANTHROPIC_VERSION,'models':s.MODELS,'policy':c.VERSION,'budgets':BUDGETS,'retries':0}


def prepare(dataset,previous,audit_dir,out):
    dataset=Path(dataset); previous=Path(previous); audit_dir=Path(audit_dir); out=Path(out)
    old=load_json(previous/'manifest.json'); summary=load_json(previous/'summary.json')
    require(old['purpose']==d.PURPOSE and summary['status']=='PREPARED_BLOCKED' and summary['rules_only_draft_exact']==1000 and summary['rules_only_scope_blocked']==0,'Previous preparation invalid')
    require(all(s.file_sha(previous/k)==v for k,v in old['output_hashes'].items()),'Previous preparation changed')
    bind=bindings(dataset); require(old['dataset_manifest_sha256']==bind['dataset_manifest_sha256'],'Dataset changed')
    for key,prior in [('source_hashes',old['bindings']['source_hashes']),('protocol_hashes',old['protocol_hashes']),('prompt_hashes',old['bindings']['prompt_hashes'])]:
        require(all(bind[key].get(k)==v for k,v in prior.items()),'Earlier source/protocol/prompt changed: '+key)
    # Selection stage may read the restricted scenario index, but never passes it to a model.
    cases,plans,_,index=d.load_dataset(dataset)
    selected,ref_ids,dist=select_cases(index); chosen=set(selected)
    jobs,_,_,old_bind=s.schedule(dataset)
    require(jobs==load_json(previous/'schedule.json'),'Original requests changed')
    require({k:v for k,v in old_bind.items() if k!='source_hashes'}=={k:v for k,v in old['bindings'].items() if k!='source_hashes'},'Original schedule binding changed')
    jobs=[j for j in jobs if j['case_id'] in chosen]
    require(len(jobs)==len({j['job_id'] for j in jobs})==4000,'Invalid amended schedule')
    audit=load_json(audit_dir/'audit.json'); require(audit['status']=='PASS','Pilot audit failed')
    pilot=select_pilot(audit['rows']); costs=d.estimate(audit_dir)
    est={k:str((Decimal(v['pilot_estimated_usd'])*1000/v['pilot_requests']).quantize(Decimal('.01'))) for k,v in costs['provider_estimates'].items()}
    out.mkdir(parents=True,exist_ok=False)
    with d.execution_lock(out):
        s.durable_write(out/'schedule.json',jobs)
        s.durable_write(out/'selected_cases.json',selected)
        s.durable_write(out/'restricted_review_selection.json',{'reference_case_ids':ref_ids,'development_response_ids':pilot,'formal_selection_pending':True})
        s.durable_write(out/'review_design.json',review_design())
        report={'purpose':PURPOSE,'status':'AMENDED_PREPARED_NOT_FROZEN','dataset_cases':len(cases),'selected_cases':len(selected),'scenario_counts':dist,'scheduled_requests':len(jobs),'unique_jobs':len({j['job_id'] for j in jobs}),'by_provider':dict(Counter(j['provider'] for j in jobs)),'rules_only_baseline_cases':1000,'review_assignments':392,'reference_review_selected':120,'development_review_selected':32,'formal_review_pending':200,'secondary_review_pending':40,'projected_usd_by_provider':est,'projected_total_usd':str(sum(map(Decimal,est.values()))),'budget_usd_by_provider':BUDGETS,'budget_total_usd':'70.00','actual_generation_requests':0,'independent_review_complete':False,'formal_run_authorized':False}
        s.durable_write(out/'summary.json',report)
        manifest={'purpose':PURPOSE,'created_at_utc':p.utc(),'accounting_period':'2026-01','synthetic':True,'binding':bind,'previous_manifest_sha256':s.file_sha(previous/'manifest.json'),'pilot_audit_sha256':s.file_sha(audit_dir/'audit.json'),'files':{f.name:s.file_sha(f) for f in out.glob('*.json')},'independent_review_complete':False,'formal_run_authorized':False}
        s.durable_write(out/'manifest.json',manifest)
    return report


def check_candidate(dataset,folder):
    folder=Path(folder); m=load_json(folder/'manifest.json')
    require(m['purpose']==PURPOSE and m['formal_run_authorized'] is False and m['independent_review_complete'] is False,'Wrong candidate')
    require(m['binding']==bindings(dataset),'Candidate bindings changed')
    require(set(m['files'])=={'schedule.json','selected_cases.json','restricted_review_selection.json','review_design.json','summary.json'},'Candidate inventory changed')
    require(all(s.file_sha(folder/k)==v for k,v in m['files'].items()),'Candidate file modified')
    selected=load_json(folder/'selected_cases.json'); require(len(selected)==len(set(selected))==500,'Wrong selection count')
    jobs,cases,plans,_=s.schedule(dataset) # input-only loader, no reference answers
    chosen=set(selected); require(chosen<=set(cases),'Unknown selected ID')
    jobs=[j for j in jobs if j['case_id'] in chosen]; require(jobs==load_json(folder/'schedule.json') and len(jobs)==4000,'Amended schedule differs')
    return m,jobs,cases,plans


def git(*args):
    return subprocess.run(['git',*args],cwd=p.ROOT,check=True,capture_output=True,text=True).stdout.strip()


def clean_commit():
    require(not git('status','--porcelain','--untracked-files=all'),'Commit all source changes before freeze or execution')
    return git('rev-parse','HEAD')


def freeze(dataset,folder,out):
    m,jobs,_,_=check_candidate(dataset,folder); commit=clean_commit()
    # Ensure freeze binds the version actually committed, including dataset and amendment.
    tracked=set(git('ls-files').splitlines())
    paths={f'trutiepro/{x}' for x in m['binding']['source_hashes']}|{f'benchmarks/protocol/{x}' for x in m['binding']['protocol_hashes']}|{f'benchmarks/prompts/{x}' for x in m['binding']['prompt_hashes']}
    rel=Path(dataset).resolve().relative_to(p.ROOT).as_posix()
    paths|={rel+'/manifest.json'}|{rel+'/'+x for x in d.load_json(Path(dataset)/'manifest.json')['sha256']}
    require(paths<=tracked,'Frozen files must be tracked by Git')
    require(git('check-ignore','results/local_step8_benchmark/manifest.json')=='results/local_step8_benchmark/manifest.json','Live result archive not ignored by Git')
    local=p.local_info(s.MODELS['ollama'])
    record={'purpose':PURPOSE,'status':'FROZEN_FOR_GENERATION_PENDING_HUMAN_REVIEW','frozen_at_utc':p.utc(),'git_commit':commit,'candidate_manifest_sha256':s.file_sha(Path(folder)/'manifest.json'),'bindings':m['binding'],'local_model':local,'planned_requests':len(jobs),'budget_total_usd':'70.00','independent_review_complete':False,'formal_run_authorized':True,'public_accuracy_claims_authorized':False}
    out=Path(out); out.mkdir(parents=True,exist_ok=False); s.durable_write(out/'manifest.json',record); return record


def execute(provider,jobs,cases,plans,out,mode,limit,resume,identity,transport,local_check=None):
    out=Path(out); budget=c.money(BUDGETS[provider]); v=make_validator(p.SCHEMA)
    require(1<=limit<=1000 and 1<=len(jobs)<=1000,'Invalid request limit')
    require(all(j['provider']==provider for j in jobs),'Provider mismatch')
    manifest={'purpose':PURPOSE if mode==MODE else 'DEVELOPMENT_SIMULATION_ONLY','mode':mode,'provider':provider,'jobs_sha256':p.digest(p.packed(jobs)),'planned':len(jobs),'budget_usd':str(budget),'identity':identity,'independent_review_complete':False}
    if not resume:
        out.mkdir(parents=True,exist_ok=False); s.durable_write(out/'manifest.json',manifest); (out/'jobs').mkdir()
    with d.execution_lock(out):
        require(load_json(out/'manifest.json')==manifest,'Journal configuration changed')
        require({x.name for x in (out/'jobs').iterdir()}<={j['job_id'] for j in jobs},'Unexpected job directories')
        done={j['job_id']:c.completed(out/'jobs'/j['job_id'],j,mode) for j in jobs if (out/'jobs'/j['job_id']).exists()}
        skipped=len(done); spent=sum((c.money(r['estimated_usd']) for r in done.values()),Decimal(0)); new=0; status='COMPLETE'
        for job in jobs:
            if job['job_id'] in done: continue
            if any(r['reserve_exceeded'] for r in done.values()): status='RESERVE_EXCEEDED'; break
            if new>=limit: status='MAX_NEW'; break
            if spent+c.reserve(provider)>budget: status='BUDGET_GATE'; break
            if local_check: local_check()
            cid=job['case_id']; row=c.execute_job(job,cases[cid],plans[cid],v,out/'jobs'/job['job_id'],mode,transport)
            done[job['job_id']]=row; new+=1; spent+=c.money(row['estimated_usd'])
            if row['reserve_exceeded']: status='RESERVE_EXCEEDED'; break
        report={'purpose':manifest['purpose'],'mode':mode,'provider':provider,'status':status,'planned':len(jobs),'completed':len(done),'new':new,'skipped':skipped,'estimated_usd':str(spent),'budget_usd':str(budget),'actual_generation_requests_this_invocation':new if mode==MODE else 0,'response_status_counts':dict(Counter(r['response_status'] for r in done.values())),'independent_review_complete':False}
        s.durable_write(out/f'summary_{len(list(out.glob("summary_*.json")))+1:03d}.json',report); return report


def simulate(provider,out,resume,limit):
    jobs,case,plan,_=c.development_plan(provider); cid=case['case_id']
    return execute(provider,jobs,{cid:case},{cid:plan},out,'SIMULATION',limit,resume,{'bindings':bindings(DATASET)},c.mock_call)


def live(provider,resume,limit):
    m,jobs,cases,plans=check_candidate(DATASET,CANDIDATE); f=load_json(FREEZE/'manifest.json')
    require(f['purpose']==PURPOSE and f['status']=='FROZEN_FOR_GENERATION_PENDING_HUMAN_REVIEW' and f['formal_run_authorized'] is True and f['public_accuracy_claims_authorized'] is False,'No generation authorization')
    require(f['candidate_manifest_sha256']==s.file_sha(CANDIDATE/'manifest.json') and f['bindings']==m['binding'] and f['git_commit']==clean_commit(),'Freeze binding changed')
    jobs=[j for j in jobs if j['provider']==provider]; require(len(jobs)==1000,'Wrong provider inventory')
    key=''
    if provider in p.KEYS:
        key=os.environ.get(p.KEYS[provider]) or getpass.getpass(p.KEYS[provider]+' (hidden): '); require(bool(key.strip()),'Missing API key')
    def local_check(): require(p.local_info(s.MODELS[provider])==f['local_model'],'Local model/runtime changed')
    if provider=='ollama': local_check()
    return execute(provider,jobs,cases,plans,RUN/provider,MODE,limit,resume,{'freeze_sha256':s.file_sha(FREEZE/'manifest.json')},lambda j,b:p.call(j['url'],provider,key,b),local_check if provider=='ollama' else None)


def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__); modes=a.add_mutually_exclusive_group(required=True)
    for mode in ('prepare','freeze','simulate','live'): modes.add_argument('--'+mode,action='store_true')
    a.add_argument('--provider',choices=tuple(BUDGETS)); a.add_argument('--resume',action='store_true'); a.add_argument('--max-new',type=int); args=a.parse_args(argv)
    if (args.simulate or args.live)!=bool(args.provider): a.error('Provider required only for execution modes')
    if (args.resume or args.max_new is not None) and not (args.live or args.simulate): a.error('Resume and limit require execution')
    try:
        if args.prepare: report=prepare(DATASET,RESULTS/'local_step7d_prepare',RESULTS/'local_step7c_audit',CANDIDATE)
        elif args.freeze: report=freeze(DATASET,CANDIDATE,FREEZE)
        elif args.simulate: report=simulate(args.provider,RESULTS/('local_step7e_sim_'+args.provider),args.resume,args.max_new if args.max_new is not None else 2)
        else: report=live(args.provider,args.resume,args.max_new if args.max_new is not None else 1000)
        print(json.dumps(report,indent=2)); return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.CalledProcessError) as exc: a.exit(2,'Execution/preparation blocked: '+str(exc)+'\n')
if __name__=='__main__': raise SystemExit(main())
