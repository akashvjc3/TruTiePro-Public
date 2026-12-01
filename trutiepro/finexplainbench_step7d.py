"""Offline protocol-freeze preparation; no authorization or model generation."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from decimal import Decimal
import json
import os
from pathlib import Path
import random
import stat
import sys
import time
from . import finexplainbench_pilot as p
from . import finexplainbench_step7c2 as s
from . import finexplainbench_step7c3 as review
from . import finexplainbench_step7c4 as c
from .finexplainbench_audit import load_dataset
from .finexplainbench_step7c import compare, draft_review, review_packets
from .claim_validation import make_validator, load_json
from .verification_step4e import derive, validate_plan, Step4DRegistry, check_claim
from .verification_step7b import evaluate

PURPOSE='FREEZE_CANDIDATE_NOT_AUTHORIZED'
DATASET='benchmarks/datasets/finexplainbench_draft_v1'
REVIEW_SEED=20261202
REVIEW_TARGET=400
SECONDARY_FRACTION=Decimal("0.10")


def release_lock(lock, attempts=6):
    """Remove only the acquired empty directory; retry transient permission failures."""
    lock=Path(lock)
    for attempt in range(attempts):
        try:
            lock.rmdir(); return
        except PermissionError:
            if attempt==attempts-1: raise
            if os.name=='nt' and lock.is_dir() and not lock.is_symlink() and not os.path.isjunction(lock):
                if not any(lock.iterdir()):
                    try: os.chmod(lock,stat.S_IWRITE)
                    except PermissionError: pass
            time.sleep(0.1*(attempt+1))


@contextmanager
def execution_lock(root):
    lock=Path(root)/'execution.lock'; lock.mkdir(exist_ok=False)
    try:
        yield
    except BaseException:
        try: release_lock(lock)
        except OSError:
            print('Lock cleanup failed; preserve journal and inspect stale lock before resuming.',file=sys.stderr)
        raise
    else:
        release_lock(lock)


def baseline(case,plan,v):
    """Rules-only D; never receives reference answers. Shares verifier logic."""
    reg=Step4DRegistry(case); validate_plan(reg,plan)
    observations=[]; blockers=[]
    for scope in plan['checks']:
        claims,reason=derive(reg,scope,v)
        if reason: blockers.append({'family':scope['family'],'reason':reason})
        for claim in claims:
            check=check_claim(reg,claim)
            c.require(check['verdict']=='VERIFIED','Derived observation not supported by rules')
            observations.append({**claim,'claim_id':f'D{len(observations)+1}','evidence_refs':check['evidence_used']})
    response={'case_id':case['case_id'],'claims':observations}
    return {'case_id':case['case_id'],'response':response,'scope_blockers':blockers,'verification_status':evaluate(case,response,plan,v)['status']}


def schedule_check(dataset,archive):
    jobs,cases,plans,binding=s.schedule(dataset)
    old=load_json(Path(archive)/'manifest.json')
    c.require(old['purpose']==s.PURPOSE and old['mode']=='SCHEDULE_ONLY' and old['formal_run_authorized'] is False,'Not original draft schedule')
    c.require(load_json(Path(archive)/'schedule.json')==jobs,'Scheduled requests changed')
    previous=old['bindings']
    c.require({k:v for k,v in previous.items() if k!='source_hashes'}=={k:v for k,v in binding.items() if k!='source_hashes'},'Prior bindings differ')
    c.require(all(binding['source_hashes'].get(k)==v for k,v in previous['source_hashes'].items()),'Prior scheduled source changed')
    return jobs,cases,plans,binding


def review_design():
    return {'status':'PROPOSED_NOT_FROZEN','seed':REVIEW_SEED,'target_completed_responses':REVIEW_TARGET,
            'secondary_review_fraction':str(SECONDARY_FRACTION),
            'strata':['provider','condition','primary_scenario','accepted'],
            'selection':'After generation, include all normal-completion outputs, including malformed. Allocate one per nonempty stratum then distribute remaining slots proportionally to remaining capacity, by largest remainder. Draw without replacement from sorted stable IDs. Keep supplemental disagreement reviews separate.',
            'unresolved':'Record missing or unresolved reviews; no selective replacement. Noncomplete generation and transport failures reported separately.',
            'selected_items':0}


def select_review_sample(jobs,index,outcomes):
    """Post-run probability selection; outcomes must cover every scheduled job.
    Values: None = no normal completion; True/False = completed, accepted/not accepted.
    The caller must derive outcomes from audited archives, not reviewer decisions.
    """
    c.require(len(jobs)==len({j['job_id'] for j in jobs}) and set(outcomes)=={j['job_id'] for j in jobs},'Incomplete or duplicate job inventory')
    rng=random.Random(REVIEW_SEED); strata=defaultdict(list)
    for j in jobs:
        accepted=outcomes[j['job_id']]
        c.require(accepted is None or type(accepted) is bool,'Invalid outcome')
        if accepted is not None:
            strata[(j['provider'],j['condition'],index[j['case_id']]['primary_scenario'],accepted)].append(j['job_id'])
    keys=sorted(strata); population=sum(map(len,strata.values())); target=min(REVIEW_TARGET,population)
    c.require(len(keys)<=target,'Sample cannot cover all nonempty strata')
    counts={k:1 for k in keys}; remaining=target-len(keys); capacity=population-len(keys)
    if remaining:
        for k in keys: counts[k]+=remaining*(len(strata[k])-1)//capacity
        for k in sorted(keys,key=lambda k:(-(remaining*(len(strata[k])-1)%capacity),k))[:target-sum(counts.values())]: counts[k]+=1
    selected=[]
    for k in keys:
        pop=sorted(strata[k]); n=counts[k]
        for jid in rng.sample(pop,n):
            selected.append({'job_id':jid,'provider':k[0],'condition':k[1],'scenario':k[2],'accepted':k[3],'population':len(pop),'sample_count':n,'weight_numerator':len(pop),'weight_denominator':n})
    c.require(len(selected)==target and len({x['job_id'] for x in selected})==target,'Invalid sample')
    secondary=set(rng.sample(sorted(x['job_id'] for x in selected),(target+9)//10))
    for x in selected: x['second_review']=x['job_id'] in secondary
    return {'seed':REVIEW_SEED,'completed_population':population,'not_completed':len(jobs)-population,'items':selected}


def estimate(audit_dir):
    rows=load_json(Path(audit_dir)/'audit.json')['rows']; grouped=defaultdict(list)
    c.require(len(rows)==176 and len({(r['provider'],r['case_id'],r['condition']) for r in rows})==176,'Unexpected pilot inventory')
    for r in rows: grouped[r['provider']].append(r)
    out={}
    for provider in s.MODELS:
        group=grouped[provider]; c.require(len(group)==44,'Missing provider pilot data')
        costs=[c.cost(provider,r['usage']) for r in group]
        out[provider]={'pilot_requests':len(group),'pilot_estimated_usd':str(sum(costs,Decimal(0))), 'projected_2000_usd':str((sum(costs,Decimal(0))*2000/len(costs)).quantize(Decimal('.01'))), 'max_observed_request_usd':str(max(costs)), 'average_latency_seconds':round(sum(r['latency_seconds'] for r in group)/len(group),3),'reservation_per_request_usd':str(c.reserve(provider))}
    return {'rates':c.RATES,'pricing_status':'PRIOR_PLANNING_RATES_NOT_REVERIFIED','provider_estimates':out,'projected_total_usd':str(sum((Decimal(x['projected_2000_usd']) for x in out.values()),Decimal(0)))}


def prepare(dataset,archive,audit_dir,package,submissions,out):
    jobs,cases,plans,binding=schedule_check(dataset,archive)
    all_cases,all_plans,refs,index=load_dataset(dataset)
    c.require(cases==all_cases and plans==all_plans,'Input mismatch')
    m=load_json(Path(package)/'manifest.json')
    c.require(m['dataset_manifest_sha256']==s.file_sha(Path(dataset)/'manifest.json') and m['audit_sha256']==s.file_sha(Path(audit_dir)/'audit.json'),'Review package bound to different data')
    expected={x['case_id']:x for x in draft_review(dataset)}; seen=set()
    pilot,key=review_packets(load_json(Path(audit_dir)/'audit.json'))
    c.require(key==load_json(Path(package)/'restricted/pilot_key.json'),'Pilot review key differs from audit')
    pilot_packets=[]
    for batch in m['batches']:
        folder=Path(package)/'reviewer_packets'/batch['batch']
        if batch['kind']=='pilot':
            pilot_packets.extend(load_json(folder/'evidence.json')); continue
        evidence=load_json(folder/'evidence.json'); proposed=load_json(folder/'proposed_references.json')
        c.require(len(evidence)==len(proposed),'Review evidence/reference count differs')
        for ev,ref in zip(evidence,proposed):
            cid=ev['case_id']; c.require(cid not in seen and cid==ref['case_id'] and {**ev,**ref}==expected[cid],'Case review packet differs'); seen.add(cid)
    c.require(seen==set(cases),'Incomplete case review packet inventory')
    c.require(pilot_packets==pilot,'Pilot review evidence differs from audit')
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    with execution_lock(out):
        rs=review.validate(package,submissions,out/'review_validation')
        v=make_validator(p.SCHEMA); results=[]
        for cid,case in cases.items():
            row=baseline(case,plans[cid],v); row['draft_comparison']=compare(row['response'],refs[cid]); results.append(row)
        counts=Counter(r['verification_status'] for r in results)
        exact=sum(r['draft_comparison']['draft_content_exact'] for r in results)
        block=sum(bool(r['scope_blockers']) for r in results)
        design=review_design(); costs=estimate(audit_dir)
        s.durable_write(out/'rules_only_baseline.json',results)
        s.durable_write(out/'review_design.json',design)
        s.durable_write(out/'cost_estimate.json',costs)
        s.durable_write(out/'schedule.json',jobs)
        blockers=['Independent reviewer identity, qualifications, conflicts and adjudication require genuine human confirmation.', 'Live formal execution and final authorization are not enabled in this preparation module.', 'Verify current API pricing and approve final spending limits.', 'Resolve verifier scope limitations and reviewer disagreements before formal freeze.']
        if rs['case_completed']!=1000 or rs['case_decision_counts'].get('APPROVE',0)!=1000: blockers.append('Reference reviews not all completed and approved.')
        if rs['pilot_completed']!=176: blockers.append('Pilot reviews not all completed.')
        if rs['self_declared_independent_labels']!=1176: blockers.append('Independent review declarations incomplete.')
        if exact!=1000 or block: blockers.append('Rules-only baseline differs from draft reference or has scope blockers.')
        summary={'purpose':PURPOSE,'status':'PREPARED_BLOCKED','planned_requests':len(jobs),'unique_jobs':len({j['job_id'] for j in jobs}),'distinct_cases':len(cases),'rules_only_cases':len(results),'rules_only_draft_exact':exact,'rules_only_status_counts':dict(counts),'rules_only_scope_blocked':block,'planned_review_items':REVIEW_TARGET,'planned_secondary_review_items':40,'selected_review_items':0,'pilot_review_completed':rs['pilot_completed'],'reference_review_completed':rs['case_completed'],'reference_approved':rs['case_decision_counts'].get('APPROVE',0),'projected_api_usd':costs['projected_total_usd'],'independent_review_complete':False,'formal_run_authorized':False,'actual_api_requests':0,'blockers':blockers}
        s.durable_write(out/'summary.json',summary)
        manifest={'purpose':PURPOSE,'created_at_utc':p.utc(),'accounting_period':'2026-01','synthetic':True,'bindings':binding,'dataset_manifest_sha256':s.file_sha(Path(dataset)/'manifest.json'),'review_package_sha256':s.file_sha(Path(package)/'manifest.json'),'protocol_hashes':{f.name:s.file_sha(f) for f in sorted((p.ROOT/'benchmarks/protocol').iterdir()) if f.is_file()},'output_hashes':{f.relative_to(out).as_posix():s.file_sha(f) for f in sorted(out.rglob('*.json'))},'independent_review_complete':False,'formal_run_authorized':False}
        s.durable_write(out/'manifest.json',manifest)
    return summary


def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--dataset',default=DATASET); a.add_argument('--schedule',default='results/local_step7c2_schedule'); a.add_argument('--audit',default='results/local_step7c_audit'); a.add_argument('--package',default='results/local_step7c3_review'); a.add_argument('--submissions',default='results/local_step7c3_submissions'); a.add_argument('--out',required=True)
    args=a.parse_args(argv); out=Path(args.out).resolve()
    if out.parent!=(p.ROOT/'results').resolve() or not out.name.startswith('local_step7d_') or out.exists(): a.error('Use a new results/local_step7d_<name> directory')
    try: print(json.dumps(prepare(args.dataset,args.schedule,args.audit,args.package,args.submissions,out),indent=2)); return 0
    except (OSError,ValueError,KeyError,TypeError) as exc: a.exit(2,'Preparation blocked: '+str(exc)+'\n')
if __name__=='__main__': raise SystemExit(main())
