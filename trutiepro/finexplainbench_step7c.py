"""Offline expanded pilot replay, draft-reference comparison and blinded review export."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
from . import finexplainbench_pilot as p
from .finexplainbench_step7b import fixtures, RUNS, SEED, evaluate, VERSION
from .finexplainbench_step7a import require, stable_report
from .claim_validation import load_json, parse_json, make_validator, response_errors
from .finexplainbench_audit import load_dataset

ACCEPTED={'ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP'}
REVIEW_SEED=761905


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(c):
    return {k:sorted(v) if k in ('source_ids','target_ids') else v
            for k,v in c.items() if k not in ('claim_id','evidence_refs')}


def compare(response, reference):
    """Exact typed observation comparison only; not independent semantic truth.
    Alternative valid observations need review. Citations assessed separately.
    """
    claims=[fields(c) for c in response['claims']]
    required=[fields(c) for c in reference['claims']]
    missing=[c for c in required if c not in claims]
    extra=[c for c in claims if c not in required]
    duplicates=sum(c in claims[:i] for i,c in enumerate(claims))
    return {'draft_content_exact':not missing and not extra and not duplicates,
            'missing_draft_observations':missing,'additional_or_different_observations':extra,
            'duplicate_observations':duplicates}


def audit_one(directory, provider, model, condition, fixture, validator):
    case,plan,reference,index=fixture
    stem=case['case_id']+'_'+condition
    paths={k:directory/f'{stem}_{k}.json' for k in ('request','raw','result')}
    request,raw,row=[load_json(paths[k]) for k in ('request','raw','result')]
    url,body=p.request_spec(provider,model,p.prompt(case,plan,validator.schema,condition))
    require(request=={'url':url,'body':body,'body_sha256':p.digest(p.packed(body))},'Request mismatch: '+stem)
    require(all(row.get(k)==v for k,v in {'case_id':case['case_id'],'condition':condition,'provider':provider,'model_requested':model,'transport':'OK'}.items()),'Result identity mismatch: '+stem)
    txt,finish,returned,usage,rid,done=p.extract(provider,raw)
    require(returned==model,'Returned model mismatch: '+stem)
    require(all(row.get(k)==v for k,v in {'raw_text':txt,'finish':finish,'model_returned':returned,'usage':usage,'response_id':rid,'complete':done}.items()),'Raw/result mismatch: '+stem)
    response=None; report=None; comparison=None; errors=None
    if not done: status='NONCOMPLETE_GENERATION'
    else:
        try: response=parse_json(txt)
        except (ValueError,TypeError): status='JSON_INVALID'
        else:
            errors=response_errors(response,case['case_id'],validator)
            status='SCHEMA_INVALID' if errors else 'SCHEMA_VALID'
            if not errors:
                report=evaluate(case,response,plan,validator)
                paths['verification']=directory/f'{stem}_verification.json'
                require(stable_report(report)==stable_report(load_json(paths['verification'])),'Verification replay mismatch: '+stem)
                comparison=compare(response,reference)
    require(row['response_status']==status,'Response status mismatch: '+stem)
    if errors is not None: require(row.get('structural_errors')==errors,'Structural error mismatch: '+stem)
    candidate=report['status'] if report else 'NOT_EVALUATED'
    strict=report['strict_status'] if report else 'NOT_EVALUATED'
    require(row.get('verification_status','NOT_EVALUATED')==candidate and row.get('strict_status','NOT_EVALUATED')==strict,'Verdict mismatch: '+stem)
    require(bool(report)==(directory/f'{stem}_verification.json').exists(),'Unexpected verification file: '+stem)
    return {'provider':provider,'model':model,'condition':condition,'case_id':case['case_id'],
            'scenario':index['primary_scenario'],'response_status':status,'candidate_status':candidate,'strict_status':strict,
            'usage':usage,'latency_seconds':row['latency_seconds'],'comparison':comparison,
            'checks':report['checks'] if report else [],'archive_sha256':{k:sha(v) for k,v in paths.items()},
            'raw_text':txt,'finish':finish,'complete':done,'response':response}


def aggregate(rows):
    return {'responses':len(rows),'response_status_counts':dict(Counter(r['response_status'] for r in rows)),
            'candidate_status_counts':dict(Counter(r['candidate_status'] for r in rows)),
            'strict_status_counts':dict(Counter(r['strict_status'] for r in rows)),
            'draft_content_exact':sum(bool(r['comparison'] and r['comparison']['draft_content_exact']) for r in rows),
            'draft_content_exact_but_not_accepted':sum(bool(r['comparison'] and r['comparison']['draft_content_exact'] and r['candidate_status'] not in ACCEPTED) for r in rows),
            'accepted_but_not_draft_content_exact':sum(bool(r['comparison'] and not r['comparison']['draft_content_exact'] and r['candidate_status'] in ACCEPTED) for r in rows),
            'claims_with_citation_errors':sum(bool(c['citation_errors']) for r in rows for c in r['checks']),
            'claims_with_scope_limit':sum(bool(c['implementation_scope_limit']) for r in rows for c in r['checks']),
            'claim_verdict_counts':dict(Counter(c['verdict'] for r in rows for c in r['checks']))}


def audit(results):
    v=make_validator(p.SCHEMA); cases=fixtures(); rows=[]
    for provider,(_,model) in RUNS.items():
        directory=Path(results)/f'local_step7b_{provider}'
        manifest=load_json(directory/'manifest.json')
        require(all(manifest.get(k)==val for k,val in {'purpose':'MULTI_SCENARIO_DEVELOPMENT_ONLY','provider':provider,'model':model,'seed':SEED,'live':True,'case_count':22,'requests_planned':44,'policy':VERSION,'retries':0,'schema_sha256':p.digest(p.packed(v.schema))}.items()),'Manifest mismatch: '+provider)
        require(load_json(directory/'development_reference.json')==[{'case_id':c['case_id'],'reference':r,'index':i} for c,_,r,i in cases],'Development labels mismatch: '+provider)
        group=[audit_one(directory,provider,model,cond,f,v) for f in cases for cond in ('A','B')]
        expected_stems={f[0]['case_id']+'_'+cond+'_result.json' for f in cases for cond in ('A','B')}
        require({x.name for x in directory.glob('*_result.json')}==expected_stems,'Unexpected result files: '+provider)
        summary=load_json(directory/'summary.json'); counts=aggregate(group)
        require(all(summary.get(k)==val for k,val in {'purpose':manifest['purpose'],'provider':provider,'live':True,'planned':44,'attempted':44,'transport_ok':44,'returned_model_matches':44,'processing_errors':0,'independent_review_complete':False,**{k:counts[k] for k in ('response_status_counts','candidate_status_counts','strict_status_counts')}}.items()),'Summary mismatch: '+provider)
        rows.extend(group)
    groups=defaultdict(list)
    for row in rows: groups[row['provider']+'_'+row['condition']].append(row)
    return {'purpose':'DEVELOPMENT_ARCHIVE_REPLAY_AND_DRAFT_REFERENCE_COMPARISON_NOT_ACCURACY','status':'PASS','distinct_cases':len(cases),'all':aggregate(rows),'by_provider_condition':{k:aggregate(v) for k,v in sorted(groups.items())},'policy_transitions':dict(Counter(r['strict_status']+' -> '+r['candidate_status'] for r in rows)),'independent_review_complete':False,'rows':rows}


def review_packets(report):
    lookup={c['case_id']:(c,plan,ref,index) for c,plan,ref,index in fixtures()}
    rng=random.Random(REVIEW_SEED); shuffled=list(report['rows']); rng.shuffle(shuffled)
    packet=[]; mapping=[]
    for i,r in enumerate(shuffled,1):
        case,plan,_,_=lookup[r['case_id']]; bid=f'REVIEW-{i:04d}'
        packet.append({'review_id':bid,'case':case,'assessment_plan':plan,'response_text':r['raw_text'], 'generation_completed_normally':r['complete']})
        mapping.append({'review_id':bid,'case_id':r['case_id'],'provider':r['provider'],'condition':r['condition']})
    return packet,mapping


def draft_review(dataset):
    cases,plans,refs,index=load_dataset(dataset)
    return [{'case_id':cid,'case':cases[cid],'assessment_plan':plans[cid], 'proposed_reference':refs[cid], 'construction_notes':index[cid], 'review_status':'PENDING'} for cid in sorted(cases)]


def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__); a.add_argument('--out',required=True); a.add_argument('--dataset',default='benchmarks/datasets/finexplainbench_draft_v1'); args=a.parse_args(argv)
    out=Path(args.out).resolve()
    if out.parent!=(p.ROOT/'results').resolve() or not out.name.startswith('local_step7c_') or out.exists(): a.error('Choose a new results/local_step7c_<name> directory')
    try:
        report=audit(p.ROOT/'results'); packet,mapping=review_packets(report); cases=draft_review(args.dataset)
        out.mkdir(parents=True,exist_ok=False)
        p.write(out/'audit.json',report); p.write(out/'blinded_pilot_responses.json',packet); p.write(out/'restricted_review_key.json',mapping); p.write(out/'draft_case_review.json',cases)
        summary={k:v for k,v in report.items() if k!='rows'}; summary.update(blinded_review_items=len(packet),draft_cases_for_review=len(cases),formal_run_authorized=False)
        p.write(out/'summary.json',summary); print(json.dumps(summary,indent=2)); return 0
    except (OSError,ValueError,KeyError,TypeError) as exc: a.exit(2,'Audit failed: '+str(exc)+'\n')

if __name__=='__main__': raise SystemExit(main())
