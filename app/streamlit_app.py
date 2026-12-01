"""TruTie Pro — local development interface (Step 11J)."""
import json
import os
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import streamlit as st
from app.security import runtime_mode, pages, data_modes
from app.backend import SCENARIOS, demo, rules_only, verify_text
from app.ingestion import FIELDS, from_json, from_csv, export_csv, bundle_id
from app.reconciliation import inventory, run_workspace, matches_active
from app.live_ai import MODELS, prepare, run, result_matches
from app.evidence_explorer import render as render_evidence
from app.benchmark_dashboard import render as render_benchmark
from app.reports import render as render_reports
from trutiepro.finexplainbench_pilot import KEYS
from app.presentation import STYLE, HERO, inventory_display

st.set_page_config(page_title='TruTie Pro | Reconciliation Workspace', page_icon='📊', layout='wide')
st.markdown(STYLE, unsafe_allow_html=True)
st.sidebar.title('TruTie Pro')
st.sidebar.caption('Every Explanation Backed by Evidence')
try:
    offline = runtime_mode() == 'offline-preview'
except ValueError:
    st.error('Invalid application mode. Start in local or offline-preview mode.'); st.stop()
page = st.sidebar.radio('Workspace', pages())
if offline:
    st.sidebar.info('Offline preview — built-in synthetic data only. No live model calls or user uploads. Not public release approval.')
st.sidebar.divider()
if page == "Benchmark analytics":
    st.title(page)
    render_benchmark(st)
    st.stop()
st.sidebar.caption('Step 11J • Offline preview • No model calls' if offline else 'Step 11J • Local development • Optional model calls')
scenario = st.sidebar.selectbox('Demo scenario', SCENARIOS, index=SCENARIOS.index('MULTI'))
variant = st.sidebar.number_input('Demo variant', min_value=0, max_value=20, value=3, step=1)
demo_case, demo_plan = demo(scenario, int(variant))
mode = st.sidebar.radio('Active data', data_modes())
loaded = st.session_state.get('loaded_bundle')
if mode == 'Loaded case' and not loaded and page != 'Data workspace':
    st.warning('Load a case in Data workspace before selecting uploaded data.')
    st.stop()
case, plan = loaded if mode == 'Loaded case' and loaded else (demo_case, demo_plan)
st.title(page)
st.caption(('User-supplied evidence; authority and completeness not authenticated' if mode == 'Loaded case' and loaded else 'Synthetic demonstration data') + ' • Not a formal benchmark run • Independent human validation pending')
st.sidebar.text('Active case: ' + case['case_id'])
identity = bundle_id(case,plan)


def tables():
    a,b=st.columns(2)
    with a:
        st.subheader('Source records')
        if case['source']: st.dataframe(case['source'], hide_index=True)
        else: st.info('No source records supplied in this case.')
    with b:
        st.subheader('Target records')
        if case['target']: st.dataframe(case['target'], hide_index=True)
        else: st.info('No target records supplied in this case.')
    st.caption('Amounts are signed integer minor units. Do not aggregate different currencies.')

if page == 'Overview':
    st.markdown(HERO, unsafe_allow_html=True)
    st.write('Explore synthetic financial records, derive typed observations with the deterministic engine, and verify a supplied structured explanation against the same evidence.')
    a,b,c=st.columns(3)
    a.metric('Supported demo scenarios',len(SCENARIOS)); b.metric('Live integrations enabled',0 if offline else len(MODELS)); c.metric('Demo variant',int(variant))
    st.info('Offline preview: explore built-in synthetic cases, deterministic verification and aggregate research. Live AI, uploaded records and pasted responses are disabled.' if offline else 'Local development workspace. Single-case ingestion, scoped reconciliation and opt-in live AI on built-in synthetic data are available. Aggregate benchmark analytics is available after importing the local research summary. Printable local HTML and JSON reports are available.')
    st.subheader('Workflow')
    st.markdown('1. Select a synthetic case in the sidebar.\n2. Inspect source, target and supporting evidence.\n3. Run deterministic analysis (or verify a pasted response in local mode).\n4. Review the actual verifier verdict and supporting checks.')
elif page == 'Data workspace':
    st.write('Load one reconciliation case using a complete JSON bundle or two CSV files and a JSON evidence/assessment plan. All data stays in this local application during ingestion.')
    st.warning('Use synthetic or authorized non-sensitive records. The engine checks supplied evidence and declared scope; it does not authenticate evidence or infer matching rules. No files are saved automatically.')
    template = {'case':demo_case,'assessment_plan':demo_plan}
    metadata = {'case':{k:v for k,v in demo_case.items() if k not in ('source','target')},'assessment_plan':demo_plan}
    with st.expander('Download synthetic templates for selected demo', expanded=True):
        st.download_button('Complete JSON bundle',json.dumps(template,indent=2),'case_bundle.json','application/json')
        st.download_button('Source CSV',export_csv(demo_case['source']),'source.csv','text/csv')
        st.download_button('Target CSV',export_csv(demo_case['target']),'target.csv','text/csv')
        st.download_button('Evidence and assessment plan JSON',json.dumps(metadata,indent=2),'evidence_plan.json','application/json')
        st.caption('USD/EUR only. Signed integer minor units (100 = $1.00 or EUR 1.00). Keep IDs and explicit group membership consistent. Header-only CSV represents an empty side, not proof of completeness.')
    kind=st.radio('Input format',['JSON bundle','CSV pair + evidence plan'])
    if kind=='JSON bundle':
        upload=st.file_uploader('Case bundle',type=['json'],key='bundle_upload')
        ready=upload is not None
    else:
        src=st.file_uploader('Source CSV',type=['csv'],key='source_csv')
        tgt=st.file_uploader('Target CSV',type=['csv'],key='target_csv')
        meta=st.file_uploader('Evidence and assessment plan JSON',type=['json'],key='metadata_json')
        with st.expander('Explicit column mapping (canonical field -> CSV header)'):
            default=json.dumps(dict(zip(FIELDS,FIELDS)),indent=2)
            sm=st.text_area('Source mapping JSON',default,key='source_mapping')
            tm=st.text_area('Target mapping JSON',default,key='target_mapping')
        ready=all(x is not None for x in (src,tgt,meta))
    if st.button('Validate and load',type='primary',disabled=not ready):
        from trutiepro.claim_validation import parse_json
        import csv
        try:
            result=from_json(upload.getvalue()) if kind=='JSON bundle' else from_csv(src.getvalue(),tgt.getvalue(),meta.getvalue(),parse_json(sm),parse_json(tm))
        except (ValueError,TypeError,KeyError,UnicodeError,RecursionError,csv.Error) as exc:
            st.error('Input rejected. Check field types, evidence IDs, assessment scope and input bounds.')
            st.caption('Previously loaded case, if any, remains unchanged.')
        else:
            st.session_state.pop('workspace_snapshot',None)
            st.session_state.pop('explorer_trace',None)
            st.session_state['loaded_bundle']=result
            st.success('Evidence structure and assessment plan validated. Select Loaded case in the sidebar.')
    current=st.session_state.get('loaded_bundle')
    if current:
        c,p=current
        st.text('Loaded case: '+c['case_id'])
        st.caption('SHA-256: '+bundle_id(c,p))
        st.caption('This is the last successfully loaded snapshot. Editing upload selections does not replace it until validation succeeds.')
        st.download_button('Download normalized case bundle',json.dumps({'case':c,'assessment_plan':p},indent=2),'normalized_case.json','application/json')
        if st.button('Clear loaded case'):
            st.session_state.pop('loaded_bundle',None)
            st.session_state.pop('workspace_snapshot',None)
            st.session_state.pop('explorer_trace',None)
            st.session_state.pop('verification-'+bundle_id(c,p),None)
            st.session_state.pop('response-'+bundle_id(c,p),None)
            st.rerun()
elif page == 'Case explorer':
    st.code(case['case_id'], language=None)
    tables()
    with st.expander('Assessment plan', expanded=True): st.json(plan)
    with st.expander('Financial evidence and policy'): st.json({k:v for k,v in case.items() if k not in ('source','target')})
    st.download_button('Download active case + plan',json.dumps({'case':case,'assessment_plan':plan},indent=2),file_name='case_bundle.json',mime='application/json')
elif page == 'Reconciliation workspace':
    st.write('Run the deterministic engine against the active case and its explicit assessment plan. A verified discrepancy is not a resolved reconciliation.')
    st.caption('Case snapshot SHA-256: '+identity)
    a,b,c=st.columns(3)
    a.metric('Source records',len(case['source']))
    b.metric('Target records',len(case['target']))
    c.metric('Declared checks',len(plan['checks']))
    st.subheader('Supplied record inventory')
    totals=inventory(case)
    if totals: st.dataframe(inventory_display(totals),hide_index=True)
    else: st.info('No supplied transaction records.')
    st.caption('Raw totals by currency, signed integer minor units. Not cutoff-adjusted, converted, matched or certified balances. Do not compare different currencies.')
    with st.expander('Declared assessment scope',expanded=True): st.json(plan)
    with st.expander('Source and target records'): tables()
    if st.button('Run reconciliation',type='primary'):
        st.session_state.pop('workspace_snapshot',None)
        try:
            st.session_state['workspace_snapshot']=run_workspace(case,plan)
        except (ValueError,TypeError,KeyError,RecursionError) as exc:
            st.error('Analysis failed or unsupported scope. No new result released.')
    snapshot=st.session_state.get('workspace_snapshot')
    if not matches_active(snapshot,case,plan):
        st.info('Run reconciliation for this active case and plan. Results from a different snapshot are not displayed.')
    else:
        report=snapshot['verification']
        status=report['status']
        if status=='ACCEPTED': st.success('Explanation status: ACCEPTED')
        elif status=='ACCEPTED_WITH_EVIDENCE_GAP': st.warning('Explanation status: ACCEPTED_WITH_EVIDENCE_GAP — evidence still missing')
        else: st.error('Explanation status: '+status+' — no accepted explanation released')
        st.caption('Engine version: '+str(report.get('version'))+' • Evaluated: '+str(report.get('evaluated_at_utc')))
        st.caption('Engine reconciliation_resolved flag: '+str(report.get('reconciliation_resolved',False))+' (declared scope only; no operational settlement or repair).')
        a,b,c=st.columns(3)
        a.metric('Derived observations',len(snapshot['observations']))
        b.metric('Verified claim checks',snapshot['verdict_counts'].get('VERIFIED',0))
        c.metric('Scope blockers',len(report.get('scope_blockers',[])))
        st.subheader('Derived observations and claim checks')
        if snapshot['observations']: st.dataframe(snapshot['observations'],hide_index=True)
        else: st.info('No derived observations available.')
        if report.get('scope_blockers'): st.warning('Unresolved assessment scopes'); st.json(report['scope_blockers'])
        if report.get('missing_observations'): st.warning('Required observations not established'); st.json(report['missing_observations'])
        if report.get('structural_errors'): st.error('Structural errors'); st.json(report['structural_errors'])
        st.subheader('Observation details')
        for claim,check in zip(snapshot['response']['claims'],report.get('checks',[])):
            with st.expander(claim['claim_id']+' • '+claim['claim_type']+' • '+check['verdict']):
                st.json(claim)
                st.write('Engine check and computed values')
                st.json(check)
        with st.expander('Full verification report'): st.json(report)
        st.download_button('Download workspace snapshot JSON',json.dumps(snapshot,indent=2,ensure_ascii=False),'reconciliation_snapshot.json','application/json')
        st.caption('Local rules-only result, not a live AI output or formal benchmark result. Export may contain supplied financial records or derived financial values; protect it accordingly.')
elif page == 'AI explanation':
    st.write('Generate one structured AI explanation, then verify it against the same supplied records and assessment plan. This is a separate application demonstration, not a formal benchmark job.')
    if mode != 'Synthetic demo':
        st.warning('Live model generation is restricted to built-in synthetic demos in Step 11J. Uploaded cases remain available for rules-only and pasted-response verification.')
        st.stop()
    provider=st.selectbox('AI provider',list(MODELS),index=0,format_func=lambda x: {'ollama':'Ollama (local endpoint)','openai':'OpenAI','anthropic':'Anthropic','gemini':'Gemini'}[x])
    condition=st.radio('Prompt condition',['A','B'],index=1,format_func=lambda x: 'A — standard structured' if x=='A' else 'B — evidence-oriented')
    st.caption('Requested model: '+MODELS[provider])
    try:
        request=prepare(case,plan,provider,condition)
    except (ValueError,TypeError,KeyError,RecursionError):
        st.error('Cannot prepare the selected demo request. No model call made.')
        st.stop()
    st.caption('Case SHA-256: '+identity+' • Request body SHA-256: '+request['body_sha256'])
    with st.expander('Inspect exact outbound request'):
        st.code(request['url'],language=None)
        st.code(json.dumps(request['body'],indent=2,ensure_ascii=False),language='json')
    if provider in KEYS:
        ready=bool(os.environ.get(KEYS[provider],'').strip())
        if not ready: st.warning('Set '+KEYS[provider]+' in the PowerShell process before starting Streamlit. No keys are entered or displayed in the app.')
        st.warning('One explicit generation sends the displayed synthetic case, plan, schema and prompt to the selected provider. It may consume API credits, even if a request fails. Provider retention and billing policies apply.')
    else:
        ready=True
        st.info('The request targets Ollama at 127.0.0.1:11434. Start the installed local model before testing. Verify your Ollama configuration is local-only; this app does not independently audit its network behavior.')
    # A form scopes authorization to the exact request and clears it after submission.
    with st.form('generate-'+request['body_sha256'],clear_on_submit=True):
        consent=st.checkbox('I authorize ONE generation using the exact synthetic request above.')
        submitted=st.form_submit_button('Generate and verify',type='primary',disabled=not ready)
    if submitted:
        if not consent:
            st.warning('Select the authorization checkbox before submitting. No generation made.')
        else:
            st.session_state.pop('live_ai_result',None)
            try:
                with st.spinner('Generating and verifying one response…'):
                    st.session_state['live_ai_result']=run(case,plan,request,consent=True)
            except (ValueError,TypeError,KeyError,RecursionError):
                st.error('Request preflight failed. No generation made.')
    result=st.session_state.get('live_ai_result')
    if result_matches(result,request):
        st.subheader('Generation result')
        st.write('Response status: '+result['response_status'])
        st.caption('Attempt '+result['attempt_id']+' • '+str(result['ended_at_utc'])+' • '+str(result['latency_seconds'])+' seconds')
        st.write('Returned model:',result.get('model_returned') or 'Not established')
        if result.get('error'):
            st.error('Request or processing failure. No explanation released. Do not assume the provider did not charge. No automatic retry.')
            st.json(result['error'])
        with st.expander('Raw model output (unverified)',expanded=True):
            if result.get('raw_text') is not None: st.code(result['raw_text'],language='json')
            else: st.info('No extracted output available.')
        report=result.get('verification')
        st.subheader('Evidence verification')
        if not report:
            st.warning('No accepted explanation released. Structural, completion or model identity checks did not establish a verifiable response.')
            if result.get('structural_errors'): st.json(result['structural_errors'])
        else:
            status=report['status']
            if status=='ACCEPTED': st.success(status+' — scoped explanation, not transaction repair')
            elif status=='ACCEPTED_WITH_EVIDENCE_GAP': st.warning(status+' — evidence still missing')
            else: st.error(status+' — no accepted explanation released')
            checks=report.get('checks',[])
            if checks: st.dataframe([{'claim_id':x['claim_id'],'claim_type':x['claim_type'],'verdict':x['verdict'],'reason':x['reason'],'evidence_used':', '.join(x['evidence_used'])} for x in checks],hide_index=True)
            if report.get('accepted') and status in ('ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP'):
                st.write('Canonical verified observations')
                st.json(report.get('canonical_verified_claims',[]))
            with st.expander('Full verification report'): st.json(report)
        with st.expander('Provider usage and provenance'):
            st.json({k:v for k,v in result.items() if k not in ('raw_text','verification','structural_errors')})
        st.download_button('Download AI demonstration result JSON',json.dumps(result,indent=2,ensure_ascii=False),'ai_demo_result.json','application/json')
        st.caption('Session-only result unless downloaded. Raw model output may be incorrect. No model accuracy or independent validation claim is made.')
    else:
        st.info('Generate for this case, provider and prompt. Results from other configurations are not displayed.')
elif page == 'Evidence explorer':
    render_evidence(st,case,plan,mode)
elif page == 'Reports':
    render_reports(st,case,plan,mode)
elif page == 'Rules-only analysis':
    tables()
    try:
        result=rules_only(case,plan)
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        st.error('Analysis could not complete within the supported scope. No result released.')
        st.stop()
    st.subheader('Deterministic result')
    st.write('Verification status:',result['verification_status'])
    st.caption('Derived by the existing engine; not an AI-generated explanation or independent accuracy measurement.')
    if result['scope_blockers']: st.warning('One or more requested scopes could not be established.')
    st.json(result)
    st.download_button('Download rules-only result',json.dumps(result,indent=2),file_name='rules_result.json',mime='application/json')
elif page == 'Verify a response':
    st.write('Paste a structured response for the active case. The existing schema and contextual verifier are used without repairing or rewriting claims.')
    st.code(case['case_id'],language=None)
    st.caption('The example below is a rules-only response, not an AI response. You can copy it into the input or edit it to test rejection.')
    try:
        example=rules_only(case,plan)['response']
    except (ValueError,TypeError,KeyError,RecursionError):
        st.warning('No rules-only example available for this input scope.')
    else:
        st.code(json.dumps(example,indent=2),language='json')
    with st.expander('Case evidence'): st.json(case)
    with st.expander('Assessment plan'): st.json(plan)
    raw=st.text_area('Structured response JSON',height=260,max_chars=200000,key='response-'+identity)
    report_key='verification-'+identity
    if st.button('Verify response',type='primary'):
        st.session_state.pop(report_key,None)
        try:
            report=verify_text(case,plan,raw)
        except (ValueError,TypeError,RecursionError):
            st.error('Invalid JSON or unsupported response structure. No claims were accepted.')
        else:
            st.session_state[report_key]=(raw,report)
    saved=st.session_state.get(report_key)
    if saved and saved[0]==raw:
        report=saved[1]
        status=report['status']
        if status=='ACCEPTED': st.success(status)
        elif status=='ACCEPTED_WITH_EVIDENCE_GAP': st.warning(status)
        else: st.error(status)
        st.json(report)
        st.download_button('Download verification report',json.dumps(report,indent=2),file_name='verification_report.json',mime='application/json')
else:
    st.subheader('Implementation status')
    st.table([{'Feature':a,'Status':b} for a,b in [('Local navigation and synthetic case exploration','Implemented'),('Rules-only analysis and pasted JSON verification','Implemented'),('Bounded CSV/JSON ingestion with explicit evidence plan','Implemented'),('Scoped reconciliation workspace with bound results','Implemented'),('Live model integrations (synthetic demos only)','Implemented; live smoke tests passed on target PC'),('Detailed evidence explorer','Implemented'),('Benchmark analytics dashboard','Implemented; local aggregate import required'),('Printable HTML and JSON reports','Implemented'),('Display and report presentation','Implemented; browser validation pending'),('Deployment hardening','Offline preview and input controls implemented; deployment review pending')]])
