"""Prepare and validate human-review packets; never authorizes model generation."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
from . import finexplainbench_pilot as p
from .claim_validation import load_json, parse_json, make_validator, response_errors
from .finexplainbench_step7c import review_packets, draft_review, ACCEPTED, aggregate

VERSION = "step7c3-review-v1"
def require(ok, message):
    if not ok: raise ValueError(message)
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def objhash(obj): return p.digest(p.packed(obj))
def text_ok(x): return isinstance(x,str) and bool(x.strip())
def utc_ok(x):
    try:
        d=datetime.fromisoformat(x.replace('Z','+00:00'))
        return d.utcoffset()==timedelta(0) and d<=datetime.now(d.tzinfo)
    except (ValueError,TypeError,AttributeError): return False
def evidence_ids(case):
    # All evidence objects in the provided case, not claim IDs.
    return {x['id'] for value in case.values() for x in (value if isinstance(value,list) else [value])
            if isinstance(x,dict) and isinstance(x.get('id'),str)}
def schema_state(item,v):
    if not item['generation_completed_normally']: return 'NONCOMPLETE_GENERATION',[]
    try: obj=parse_json(item['response_text'])
    except (ValueError,TypeError): return 'JSON_INVALID',[]
    if response_errors(obj,item['case']['case_id'],v): return 'SCHEMA_INVALID',[]
    return 'SCHEMA_VALID',obj['claims']
def pilot_label(item,v):
    state,claims=schema_state(item,v)
    return {'item_id':item['review_id'],'item_sha256':objhash(item),'review_status':'PENDING',
            'reviewed_at_utc':None,'mechanical_state':state,
            'claims':[{'claim_id':c['claim_id'],'content_verdict':None,
                       'citations':[{'evidence_id':x,'relevance':None} for x in c.get('evidence_refs',[])],
                       'supporting_evidence_ids':[],'rationale':None} for c in claims],
            'completeness':None,'missing_observations':None,'overall':None,'rationale':None}
def case_label(item):
    return {'item_id':item['case_id'],'item_sha256':objhash(item),'review_status':'PENDING',
            'reviewed_at_utc':None,'scope_complete':None,'reference_correct':None,
            'evidence_sufficient_for_reference':None,'decision':None,
            'alternative_or_missing_observations':None,'rationale':None}
def template(kind,items,v):
    return {'version':VERSION,'kind':kind,
            'reviewer':{'id':None,'qualifications':None,'relationship':'UNDECLARED','conflict_disclosure':None},
            'labels':[(pilot_label(x,v) if kind=='pilot' else case_label(x)) for x in items]}
def prepare(audit_dir,dataset,out):
    a=Path(audit_dir); out=Path(out); v=make_validator(p.SCHEMA)
    report=load_json(a/'audit.json')
    require(report['status']=='PASS' and len(report['rows'])==176 and report['distinct_cases']==22,'Unexpected development archive')
    require(len({(r['provider'],r['condition'],r['case_id']) for r in report['rows']})==176,'Duplicate development rows')
    require(report['all']==aggregate(report['rows']),'Audit summary inconsistent')
    packet,key=review_packets(report)
    require(packet==load_json(a/'blinded_pilot_responses.json') and key==load_json(a/'restricted_review_key.json'),'Blinded export differs from audit')
    cases=draft_review(dataset)
    require(len(cases)==1000 and cases==load_json(a/'draft_case_review.json'),'Draft corpus differs from audit')
    # Only local review files; no provider/condition/verification labels in pilot packets.
    out.mkdir(parents=True,exist_ok=False); (out/'reviewer_packets').mkdir(); (out/'restricted').mkdir()
    batches=[]
    for kind,items,size in [('pilot',packet,44),('case',cases,100)]:
        for i in range(0,len(items),size):
            batch=kind+f'_{i//size+1:02d}'; folder=out/'reviewer_packets'/batch; folder.mkdir()
            chunk=items[i:i+size]
            # For case review the proposed reference is available separately, so a reviewer can solve first.
            if kind=='case':
                evidence=[{k:x[k] for k in ('case_id','case','assessment_plan')} for x in chunk]
                refs=[{k:x[k] for k in ('case_id','proposed_reference','construction_notes','review_status')} for x in chunk]
                p.write(folder/'evidence.json',evidence); p.write(folder/'proposed_references.json',refs)
            else: p.write(folder/'evidence.json',chunk)
            p.write(folder/'blank_labels.json',template(kind,chunk,v))
            batches.append({'batch':batch,'kind':kind,'count':len(chunk),'files':{f.name:sha(f) for f in folder.iterdir()}})
    p.write(out/'restricted'/'pilot_key.json',key)
    manifest={'version':VERSION,'created_at_utc':p.utc(),'schema_sha256':sha(p.SCHEMA),
              'audit_sha256':sha(a/'audit.json'),'dataset_manifest_sha256':sha(Path(dataset)/'manifest.json'),
              'pilot_key_sha256':sha(out/'restricted'/'pilot_key.json'),'batches':batches,
              'independent_review_complete':False,'formal_run_authorized':False}
    p.write(out/'manifest.json',manifest)
    summary={'status':'PREPARED_NOT_REVIEWED','pilot_items':len(packet),'draft_case_items':len(cases),
             'pilot_batches':4,'case_batches':10,'completed_labels':0,'formal_run_authorized':False}
    p.write(out/'summary.json',summary)
    return summary
def check_reviewer(meta):
    require(set(meta)=={'id','qualifications','relationship','conflict_disclosure'},'Unexpected reviewer fields')
    require(meta['relationship'] in ('INDEPENDENT','AUTHOR_OR_CONTRIBUTOR','UNDECLARED'),'Invalid reviewer relationship')
    require(text_ok(meta['id']) and text_ok(meta['qualifications']) and text_ok(meta['conflict_disclosure']),
            'Reviewer ID, qualifications and conflict disclosure required')
    return meta['relationship']=='INDEPENDENT'
def validate_pilot(label,item,blank):
    state=blank['mechanical_state']
    require(label['mechanical_state']==state,'Mechanical state modified')
    require(isinstance(label['claims'],list) and len(label['claims'])==len(blank['claims']),'Wrong number of claim labels')
    ids=evidence_ids(item['case']); factual_errors=[]; citation_errors=[]; unresolved=False
    for c,b in zip(label['claims'],blank['claims']):
        require(set(c)==set(b) and c['claim_id']==b['claim_id'],'Claim identity modified')
        require(c['content_verdict'] in ('SUPPORTED','CONTRADICTED','UNVERIFIABLE','UNRESOLVED'),'Invalid content verdict')
        require(text_ok(c['rationale']),'Claim rationale required')
        refs=c['supporting_evidence_ids']
        require(isinstance(refs,list) and all(isinstance(x,str) and x in ids for x in refs),'Unknown supporting evidence')
        require(c['content_verdict']!='SUPPORTED' or refs,'Supported claims require actual evidence IDs')
        require(isinstance(c['citations'],list) and len(c['citations'])==len(b['citations']),'Citation count changed')
        for cit,original in zip(c['citations'],b['citations']):
            require(set(cit)==set(original) and cit['evidence_id']==original['evidence_id'],'Citation identity changed')
            rel=cit['relevance']; eid=cit['evidence_id']
            require(rel in ('DIRECT','CONTEXTUAL','UNRELATED','UNKNOWN','UNRESOLVED'),'Invalid citation verdict')
            require((rel=='UNKNOWN')==(eid not in ids) or rel=='UNRESOLVED','Citation existence judgment inconsistent')
            if rel in ('UNRELATED','UNKNOWN'): citation_errors.append(c['claim_id'])
            if rel=='UNRESOLVED': unresolved=True
        if c['content_verdict'] in ('CONTRADICTED','UNVERIFIABLE'): factual_errors.append(c['content_verdict'])
        if c['content_verdict']=='UNRESOLVED': unresolved=True
    completeness=label['completeness']
    require(completeness in ('COMPLETE','INCOMPLETE','UNRESOLVED','NOT_ASSESSABLE'),'Invalid completeness')
    if state!='SCHEMA_VALID':
        require(completeness=='NOT_ASSESSABLE' and label['missing_observations'] is None,'Invalid/noncomplete output is not semantically labeled')
        expected='NOT_COMPLETED' if state=='NONCOMPLETE_GENERATION' else 'DEFECTIVE'
    else:
        require(completeness!='NOT_ASSESSABLE','Schema-valid response needs completeness assessment')
        if completeness=='INCOMPLETE': require(text_ok(label['missing_observations']),'Describe missing observations')
        if completeness=='COMPLETE': require(label['missing_observations'] in (None,''),'Complete response cannot list missing observations')
        expected=('DEFECTIVE' if factual_errors or citation_errors or completeness=='INCOMPLETE'
                  else 'UNRESOLVED' if unresolved or completeness=='UNRESOLVED' else 'CORRECT')
    require(label['overall']==expected,'Overall verdict conflicts with individual assessments; expected '+expected)
    return {'overall':expected,'has_contradicted': 'CONTRADICTED' in factual_errors,
            'has_unverifiable':'UNVERIFIABLE' in factual_errors,'has_citation_error':bool(citation_errors),
            'has_unresolved_claim_or_citation':unresolved,'completeness':completeness}
def validate_case(label):
    fields=[label[k] for k in ('scope_complete','reference_correct','evidence_sufficient_for_reference')]
    require(all(x in ('YES','NO','UNRESOLVED') for x in fields),'Invalid case-review assessment')
    expected='REVISION_REQUIRED' if 'NO' in fields else 'UNRESOLVED' if 'UNRESOLVED' in fields else 'APPROVE'
    require(label['decision']==expected,'Case decision conflicts with individual assessments')
    if expected!='APPROVE': require(text_ok(label['alternative_or_missing_observations']),'Describe required changes or unresolved issue')
    return {'decision':expected}
def validate(package,submissions,out):
    package=Path(package); submissions=Path(submissions); out=Path(out); m=load_json(package/'manifest.json')
    require(m['version']==VERSION and m['schema_sha256']==sha(p.SCHEMA),'Review package schema/version changed')
    require(m['formal_run_authorized'] is False and m['independent_review_complete'] is False,'Unexpected manifest state')
    require(m['pilot_key_sha256']==sha(package/'restricted'/'pilot_key.json'),'Restricted key changed')
    require(len(m['batches'])==14 and len({b['batch'] for b in m['batches']})==14,'Unexpected batch inventory')
    v=make_validator(p.SCHEMA); records=[]; pending=Counter(); missing=[]; reviewed=set(); allowed=set()
    for b in m['batches']:
        folder=package/'reviewer_packets'/b['batch']; allowed.add(b['batch']+'.json')
        require({x.name for x in folder.iterdir()}==set(b['files']),'Reviewer packet modified')
        for name,h in b['files'].items(): require(sha(folder/name)==h,'Reviewer packet hash mismatch: '+b['batch'])
        items=load_json(folder/'evidence.json')
        if b['kind']=='case':
            refs=load_json(folder/'proposed_references.json')
            require(len(items)==len(refs) and all(x['case_id']==y['case_id'] for x,y in zip(items,refs)),'Case references misaligned')
            items=[{**x,**y} for x,y in zip(items,refs)]
        blank=template(b['kind'],items,v)
        require(blank==load_json(folder/'blank_labels.json') and len(items)==b['count'],'Blank labels mismatch')
        path=submissions/(b['batch']+'.json')
        if not path.exists():
            missing.append(b['batch']); pending[b['kind']]+=len(items); continue
        submitted=load_json(path)
        require(set(submitted)==set(blank) and submitted['version']==VERSION and submitted['kind']==b['kind'],'Incorrect submission header')
        labels=submitted['labels']; require(isinstance(labels,list) and len(labels)==len(items),'Incomplete label inventory; retain pending rows')
        done=[x for x in labels if x.get('review_status')=='COMPLETE']
        declared=check_reviewer(submitted['reviewer']) if done else False
        for label,item,base in zip(labels,items,blank['labels']):
            require(set(label)==set(base) and all(label[k]==base[k] for k in ('item_id','item_sha256')),'Review item identity/hash mismatch')
            if label['review_status']=='PENDING': pending[b['kind']]+=1; continue
            require(label['review_status']=='COMPLETE' and utc_ok(label['reviewed_at_utc']) and text_ok(label['rationale']),'Completed label needs rationale and genuine UTC timestamp')
            require((b['kind'],label['item_id']) not in reviewed,'Duplicate primary label')
            reviewed.add((b['kind'],label['item_id']))
            verdict=validate_pilot(label,item,base) if b['kind']=='pilot' else validate_case(label)
            records.append({'kind':b['kind'],'item_id':label['item_id'],'reviewer':submitted['reviewer'],
                            'self_declared_independent':declared,'submission_sha256':sha(path), 'label':label,**verdict})
    require({x.name for x in submissions.iterdir() if x.is_file() and x.suffix=='.json'}<=allowed,'Unexpected submission filename')
    summary={'status':'RECORDED_NOT_AUTHENTICATED','pilot_completed':sum(r['kind']=='pilot' for r in records),
             'case_completed':sum(r['kind']=='case' for r in records),'pending':dict(pending),
             'missing_batches':missing,'self_declared_independent_labels':sum(r['self_declared_independent'] for r in records),
             'pilot_overall_counts':dict(Counter(r['overall'] for r in records if r['kind']=='pilot')),
             'case_decision_counts':dict(Counter(r['decision'] for r in records if r['kind']=='case')),
             'independent_review_complete':False,'formal_run_authorized':False}
    out.mkdir(parents=True,exist_ok=False)
    p.write(out/'review_records.json',records); p.write(out/'summary.json',summary)
    return summary
def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--audit',default='results/local_step7c_audit')
    a.add_argument('--dataset',default='benchmarks/datasets/finexplainbench_draft_v1')
    a.add_argument('--package'); a.add_argument('--submissions'); a.add_argument('--out',required=True)
    args=a.parse_args(argv); out=Path(args.out).resolve()
    if out.parent!=(p.ROOT/'results').resolve() or not out.name.startswith('local_step7c3_') or out.exists():
        a.error('Use a new results/local_step7c3_<name> directory')
    if bool(args.package)!=bool(args.submissions): a.error('Provide both --package and --submissions to validate labels')
    try:
        result=validate(args.package,args.submissions,out) if args.package else prepare(args.audit,args.dataset,out)
        print(json.dumps(result,indent=2)); return 0
    except (OSError,ValueError,KeyError,TypeError) as e: a.exit(2,'Review preparation/validation blocked: '+str(e)+'\n')
if __name__=='__main__': raise SystemExit(main())
