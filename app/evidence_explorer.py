"""Offline claim-to-evidence drill-down; no model generation or file writes."""
import json
from copy import deepcopy
from app.backend import verify_text, rules_only
from app.security import response_sources, bounded_response
from app.ingestion import validate_bundle, bundle_id, json_input
from app.live_ai import prepare, result_matches
from trutiepro.claim_validation import parse_json
from app.presentation import display_field_rows
from trutiepro.verification_step4e import Step4DRegistry


def inspect_evidence(case, plan):
    case, plan = validate_bundle(deepcopy({'case':case,'assessment_plan':plan}))
    return {key:{'kind':kind,'record':record} for key,(kind,record) in sorted(Step4DRegistry(case).entries.items())}


def field_rows(claim, check):
    rows=[]
    for key, computed in (check.get('computed') or {}).items():
        present=key in claim
        equal=present and json.dumps(claim[key],sort_keys=True)==json.dumps(computed,sort_keys=True)
        rows.append({'field':key,'submitted':json.dumps(claim[key],ensure_ascii=False) if present else '(not submitted)',
                     'computed':json.dumps(computed,ensure_ascii=False),
                     'comparison':'EQUAL' if equal else 'DIFFERENT' if present else 'COMPUTED_ONLY'})
    return rows


def trace(case, plan, raw, origin='Pasted response'):
    registry=inspect_evidence(case,plan)
    bounded_response(raw)
    try:
        response=parse_json(raw)
    except (ValueError,TypeError,RecursionError):
        return {'bundle_sha256':bundle_id(case,plan),'origin':origin,'status':'JSON_INVALID','claims':[], 'verification':None}
    report=verify_text(case,plan,raw)
    rows=[]
    checks=report.get('checks',[])
    claims=response.get('claims',[]) if isinstance(response,dict) else []
    if checks and [c['claim_id'] for c in claims]!=[c['claim_id'] for c in checks]:
        raise ValueError('Claim/check alignment mismatch.')
    for claim,check in zip(claims,checks):
        cited=claim.get('evidence_refs',[])
        direct=check.get('direct_evidence_refs',[])
        contextual=check.get('contextual_evidence_refs',[])
        used=check.get('evidence_used',[])
        ids=sorted(set(cited+direct+contextual+used+claim['source_ids']+claim['target_ids']))
        links=[]
        for key in ids:
            entry=registry.get(key)
            links.append({'id':key,'kind':entry['kind'] if entry else 'ABSENT',
                          'exists':entry is not None,'source_or_target_id':key in claim['source_ids']+claim['target_ids'],
                          'model_or_response_citation':key in cited,'direct_citation':key in direct,
                          'contextual_citation':key in contextual,'engine_evidence_used':key in used})
        rows.append({'claim_id':claim['claim_id'],'claim_type':claim['claim_type'],'verdict':check['verdict'],
                     'reason':check['reason'],'claim':claim,'check':check,'fields':field_rows(claim,check),'links':links})
    return {'bundle_sha256':bundle_id(case,plan),'origin':origin,'status':report['status'],'claims':rows,'verification':report}


def replay_demo(case,plan,result):
    """Replay only extracted text; ignore uploaded verification and provider claims as proof."""
    if not isinstance(result,dict): raise ValueError('Expected an application demo result object.')
    request=prepare(case,plan,result.get('provider'),result.get('condition'))
    if not result_matches(result,request) or result.get('case_id')!=case['case_id']:
        raise ValueError('Demo export does not match active case, provider, prompt and request fingerprint.')
    if result.get('normally_completed') is not True or result.get('model_returned')!=request['model_requested']:
        raise ValueError('Export does not declare normal completion and matching model identity.')
    if result.get('response_status') not in ('SCHEMA_VALID','SCHEMA_INVALID','JSON_INVALID'):
        raise ValueError('Export does not contain a replayable generation status.')
    return trace(case,plan,result.get('raw_text'),'Demo export replay (provider metadata unverified)')


def render(st,case,plan,mode):
    identity=bundle_id(case,plan)
    st.write('Inspect the supplied evidence, submitted claim values and values computed by the verifier. No AI calls are made on this page.')
    st.caption('Active case SHA-256: '+identity+' • Evidence authority and completeness are not authenticated.')
    registry=inspect_evidence(case,plan)
    st.subheader('Evidence inventory')
    kinds=sorted({x['kind'] for x in registry.values()})
    kind=st.selectbox('Evidence category',['All categories']+kinds,key='explorer_kind')
    visible=[key for key,v in registry.items() if kind=='All categories' or v['kind']==kind]
    if visible:
        st.dataframe([{'evidence_id':key,'category':registry[key]['kind']} for key in visible],hide_index=True)
        eid=st.selectbox('Inspect evidence ID',visible,key='explorer_eid-'+identity+'-'+kind)
        st.json(registry[eid]['record'])
    with st.expander('Declared assessment plan'): st.json(plan)
    st.subheader('Claim-to-evidence trace')
    sources=response_sources(mode,last_live=True)
    source=st.radio('Response to inspect',sources,key='explorer_source')
    raw=None; result=None
    if source=='Paste structured response':
        raw=st.text_area('Structured response JSON',height=220,max_chars=200000,key='explorer_raw-'+identity)
    elif source=='Saved AI demo JSON':
        upload=st.file_uploader('AI demonstration result JSON',type=['json'],key='explorer_upload')
        if upload:
            try: result=json_input(upload.getvalue())
            except (ValueError,TypeError,UnicodeError,RecursionError): st.error('Invalid or oversized JSON export.')
    elif source=='Last live AI result':
        result=st.session_state.get('live_ai_result')
        if result: st.caption('Last session result; replay requires the same active case.')
        else: st.info('No live result in this session. Use a saved JSON export instead.')
    ready=source=='Rules-only observations' or bool(raw) or result is not None
    if st.button('Trace claims',type='primary',disabled=not ready):
        st.session_state.pop('explorer_trace',None)
        try:
            if source=='Rules-only observations':
                report=trace(case,plan,json.dumps(rules_only(case,plan)['response']),source)
            elif source=='Paste structured response': report=trace(case,plan,raw,source)
            else: report=replay_demo(case,plan,result)
        except (ValueError,TypeError,KeyError,RecursionError): st.error('Cannot trace this response. Check case identity, input format and completion status.')
        else:
            st.session_state['explorer_trace']=(identity,source,raw,result,report)
    saved=st.session_state.get('explorer_trace')
    if not saved or saved[:4]!=(identity,source,raw,result):
        st.info('Trace the active selection. Results from other inputs are hidden.'); return
    report=saved[4]
    status=report['status']
    st.caption(report['origin']+' • Offline replay, not an independently authenticated provider record.')
    if status=='ACCEPTED': st.success(status+' — scoped explanation only')
    elif status=='ACCEPTED_WITH_EVIDENCE_GAP': st.warning(status+' — evidence still missing')
    else: st.error(status+' — no accepted explanation released')
    claims=report['claims']
    if claims:
        st.dataframe([{k:x[k] for k in ('claim_id','claim_type','verdict','reason')} for x in claims],hide_index=True)
        choice=st.selectbox('Inspect claim',[x['claim_id'] for x in claims],key='explorer_claim-'+identity)
        row=next(x for x in claims if x['claim_id']==choice)
        st.write('Verifier verdict: '+row['verdict']); st.write(row['reason'])
        st.subheader('Submitted versus computed values')
        if row['fields']: st.dataframe(display_field_rows(row),hide_index=True)
        else: st.info('The verifier did not compute comparable fields for this claim.')
        st.caption('Field comparison is diagnostic only. The engine verdict also depends on scope, predicates, evidence and completeness.')
        st.subheader('Evidence links')
        if row['links']:
            st.dataframe(row['links'],hide_index=True)
            st.caption('Engine evidence used is distinct from a submitted citation. Context-only links do not establish numerical proof. A listed link does not imply a claim is verified.')
            link=st.selectbox('Inspect linked evidence',[x['id'] for x in row['links']],key='explorer_link-'+identity+'-'+choice)
            if link in registry: st.json(registry[link]['record'])
            else: st.warning('Evidence ID is not present in the active registry.')
        with st.expander('Original typed claim'): st.json(row['claim'])
        with st.expander('Full engine claim check (including citation errors)'): st.json(row['check'])
    verification=report.get('verification')
    if verification:
        if verification.get('missing_observations'): st.warning('Missing required observations'); st.json(verification['missing_observations'])
        if verification.get('scope_blockers'): st.warning('Scope blockers'); st.json(verification['scope_blockers'])
        if verification.get('errors'): st.json(verification['errors'])
    with st.expander('Full offline replay report'): st.json(report)
    st.download_button('Download evidence trace JSON',json.dumps(report,indent=2,ensure_ascii=False),'evidence_trace.json','application/json')
    st.caption('Explicit local export; may contain supplied financial values. No automatic file saving.')
