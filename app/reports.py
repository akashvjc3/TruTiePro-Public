"""Step 11G: offline, explicit HTML/JSON exports, no provider calls."""
import json
from datetime import datetime, timezone
from html import escape
from app.security import response_sources
from app.backend import rules_only
from app.presentation import display_field_rows, report_stem
from app.ingestion import validate_bundle, bundle_id, json_input
from app.evidence_explorer import trace, replay_demo
from app.benchmark_dashboard import load, validate_bundle as validate_benchmark, metrics, PROVIDERS


def enc(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, indent=2)


def h(x):
    return escape(str(x), quote=True)


def table(headers, rows):
    return '<table><thead><tr>'+''.join('<th>'+h(k)+'</th>' for k in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+h(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'


def page(title, body):
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>'''+h(title)+''' | TruTie Pro</title><style>
@page{size:letter;margin:0.55in} .kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:18px 0}.kpi{border:1px solid #d5e1e8;border-top:4px solid #126d70;padding:12px;border-radius:7px}.kpi strong{display:block;font-size:22px}.bartrack{height:12px;background:#e4edf0;border-radius:6px;overflow:hidden}.barfill{height:12px;background:#126d70}.barrow{display:grid;grid-template-columns:150px 1fr 70px;gap:10px;align-items:center;margin:8px 0}.kpis,.barrow{break-inside:avoid} @media(max-width:650px){.kpis{grid-template-columns:1fr}.barrow{grid-template-columns:100px 1fr 55px}}
body{font:15px/1.55 system-ui,sans-serif;color:#183040;background:#f1f5f7;margin:0}main{max-width:1000px;margin:28px auto;padding:36px;background:white;border-top:6px solid #157d83}h1{font-size:30px;line-height:1.2}h2{font-size:21px;border-bottom:1px solid #ced9df;padding-bottom:6px;margin-top:28px}h3{font-size:16px}small,.muted{color:#4e6370}.notice{background:#fff4d6;border-left:4px solid #a36a00;padding:12px}table{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px;table-layout:auto}td,th{border-bottom:1px solid #dce4e9;text-align:left;padding:8px;overflow-wrap:anywhere}th{background:#e7f1f3;word-break:normal}td:first-child{min-width:105px}th:nth-child(2){min-width:45px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;background:#f0f4f6;padding:12px}footer{margin-top:32px;border-top:1px solid #dce4e9;padding-top:12px}.bad{color:#9a2432}.good{color:#11634d}@media print{body{background:white}main{margin:0;padding:0;border:0;max-width:none}thead{display:table-header-group}tr{break-inside:avoid}h2,h3{break-after:avoid}pre{font-size:10px}table{font-size:10px}td,th{padding:6px}}
</style></head><body><main><small>TRUTIE PRO | EVERY EXPLANATION BACKED BY EVIDENCE</small><h1>'''+h(title)+'</h1>'+body+'<footer>TruTie Pro • Local preliminary development report • Independent human validation pending • Not approved for public release</footer></main></body></html>'


def stamp(): return datetime.now(timezone.utc).isoformat()


def case_report(case, plan, source, *, raw=None, demo_result=None):
    case,plan=validate_bundle({'case':case,'assessment_plan':plan})
    if source=='Rules-only observations':
        raw=enc(rules_only(case,plan)['response']); result=trace(case,plan,raw,source)
    elif source=='Paste structured response':
        result=trace(case,plan,raw,source)
    elif source=='Saved AI demo JSON':
        result=replay_demo(case,plan,demo_result);raw=demo_result['raw_text']
    else: raise ValueError('Unknown report source')
    return {'report_type':'LOCAL_CASE_REPLAY','created_at_utc':stamp(),'bundle_sha256':bundle_id(case,plan),'case_id':case['case_id'],'source':source,'case':case,'assessment_plan':plan,'raw_response':raw,'trace':result,'independent_review_complete':False,'public_release_authorized':False}


def case_html(r):
    t=r['trace'];v=t.get('verification') or {};status=t['status']
    accepted=v.get('accepted') is True and status in ('ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP')
    b='<p class="notice">Local case replay only. Supplied evidence and scope are not authenticated. This is not a formal benchmark result, independent validation or transaction repair. Exports may contain financial data.</p>'
    b+=table(['Report detail','Value'], [('Case',r['case_id']),('Generated UTC',r['created_at_utc']),('Source',t['origin']),('Bundle SHA-256',r['bundle_sha256']),('Verification status',status),('Declared scope resolved',v.get('reconciliation_resolved','Not established')),('Engine version',v.get('version','Not established'))])
    b+='<h2>Claim verification</h2>'
    if t['claims']:
        b+=table(['Claim','Type','Verdict','Reason'],[(x['claim_id'],x['claim_type'],x['verdict'],x['reason']) for x in t['claims']])
    else: b+='<p>No claim-level checks established.</p>'
    for x in t['claims']:
        b+='<h3>'+h(x['claim_id'])+' — '+h(x['claim_type'])+'</h3>'
        if x['fields']:
            b+=table(['Field (currency display + original minor units)' ,'Submitted','Computed','Comparison'],[(f['field'],f['submitted'],f['computed'],f['comparison']) for f in display_field_rows(x)])
        else: b+='<p>No comparable computed fields.</p>'
        b+=table(['Evidence ID','Category','Exists','Direct citation','Contextual citation','Engine used'],[(f['id'],f['kind'],f['exists'],f['direct_citation'],f['contextual_citation'],f['engine_evidence_used']) for f in x['links']])
    b+='<p class="muted">Money fields show currency-formatted values where the engine establishes currency, alongside original signed integer minor units (100 = 1 USD or EUR). Field comparisons are diagnostic, not the entire verification decision.</p><h2>Release decision</h2>'
    if accepted:
        if status=='ACCEPTED_WITH_EVIDENCE_GAP': b+='<p class="notice">Accepted explanation explicitly acknowledges missing evidence; reconciliation is not established as complete.</p>'
        b+='<p>Accepted scoped observations:</p><pre>'+h(enc(v.get('canonical_verified_claims',[])))+'</pre>'
    else: b+='<p class="bad">No accepted explanation released.</p>'
    b+='<h2>Outstanding checks and errors</h2><pre>'+h(enc({k:v.get(k,[]) for k in ('missing_observations','scope_blockers','structural_errors','errors')}))+'</pre>'
    b+='<h2>Reproduction</h2><p>Download the companion JSON for supplied case, plan, raw response and replay details. Imported demo metadata is not independently authenticated. The HTML contains a selected diagnostic view, not the complete evidence bundle.</p>'
    return page('Financial reconciliation verification report',b)


def benchmark_html(b):
    validate_benchmark(b);g=b['groups']
    body='<p class="notice">Preliminary automated findings on synthetic data. Independent human review pending. Not approved for public release. Actual generation: '+h(b['generation_date_utc'])+' UTC; simulated accounting period: '+h(b['accounting_period'])+'.</p>'
    body+='<p>500 financial cases × 4 models × 2 prompting conditions = 4,000 outputs; 1,000 cases in the full synthetic dataset.</p><p>Report created UTC: '+h(stamp())+'<br>Frozen commit: '+h(b['frozen_git_commit'])+'</p>'
    a=g['all']; n=a['n']; valid=a['valid']; acc=a['accepted']
    body+='<h2>Executive summary</h2><div class="kpis">'+''.join('<div class="kpi"><strong>'+h(value)+'</strong>'+h(label)+'</div>' for label,value in [('Archived outputs',f'{n:,}'),('Flagged among valid',f'{100*a["flagged"]/valid:.2f}%'),('Accepted among all',f'{100*acc/n:.2f}%')])+'</div>'
    body+=f'<p>{acc:,} outputs were accepted; {a["accepted_exact"]:,} of these matched the constructed references. This is not independent financial accuracy. {n-acc:,} outputs were withheld, and {n-valid:,} were structurally invalid.</p>'
    body+='<h2>Acceptance coverage by model</h2><p>Percent of all outputs accepted (0–100%). Not a measure of independent accuracy.</p>'
    for provider,model in PROVIDERS.items():
        r=g[provider]; v=100*r['accepted']/r['n']
        body+='<div class="barrow"><span>'+h(model)+'</span><div class="bartrack"><div class="barfill" style="width:'+f'{v:.4f}'+'%"></div></div><strong>'+f'{v:.2f}%</strong></div>'
    for name in ('all','cloud_only'):
        a=g[name];n=a['n'];v=a['valid'];acc=a['accepted'];body+='<h2>'+('All four models' if name=='all' else 'Three cloud models (sensitivity analysis)')+'</h2>'
        counts=[('Structural validity',v,n),('Contradicted claim present',a['contradicted'],n),('Unverifiable claim present',a['unverifiable'],n),('Either verdict among valid',a['flagged'],v),('Either verdict observed among all',a['flagged'],n),('Draft agreement',a['exact'],n),('Accepted including gaps',acc,n),('Accepted with evidence gap',a['gap'],n),('Accepted draft agreement',a['accepted_exact'],acc),('Draft-exact retention',a['accepted_exact'],a['exact']),('Strict policy accepted',a['strict_accepted'],n)]
        body+=table(['Metric','Count','Denominator','Rate'],[(k,x,y,f'{100*x/y:.2f}%' if y else 'N/A') for k,x,y in counts])
        body+=f'<p>{n-v:,} structurally invalid outputs were not semantically evaluated. {n-acc:,} outputs withheld. Contradicted and unverifiable overlap; either verdict counts each output once.</p>'
    body+='<h2>Model comparison</h2>'
    headers=list(metrics(g['all']));fmt=lambda r:[f'{x:.2f}' if isinstance(x,float) else x for x in metrics(r).values()]
    body+=table(['Model',*headers],[(m,*fmt(g[p])) for p,m in PROVIDERS.items()])
    body+='<h2>Prompt comparison</h2>'+table(['Model','A draft agreement (%)','B draft agreement (%)','B minus A (pp)'],[(m,f'{g[p+"_A"]["exact"]/5:.2f}',f'{g[p+"_B"]["exact"]/5:.2f}',f'{(g[p+"_B"]["exact"]-g[p+"_A"]["exact"])/5:.2f}') for p,m in PROVIDERS.items()])
    body+='<h2>All-model scenario comparison</h2>'+table(['Scenario',*headers],[(s,*fmt(r)) for s,r in b['scenarios'].items()])
    body+='<p class="notice">GL_MAPPING: investigate omissions and assessment design before attributing all failures to AI.</p><h2>Conditional statistical uncertainty (all models)</h2>'+table(['Metric','Estimate (% or pp)','95% lower','95% upper'],[(k,f'{x["estimate_pct_or_pp"]:.4f}',*[f'{y:.4f}' for y in x['percentile_95_interval']]) for k,x in b['intervals'].items()])
    body+='<p>2,000 scenario-stratified paired case-cluster bootstrap replicates. Conditional on the synthetic design, not real-bank prevalence or independent financial accuracy.</p><h2>Interpretation and limitations</h2><p>Accepted draft agreement uses constructed typed observations and excludes withheld outputs. Filtering is not correction. Rules-only comparator matches '+h(b['baseline_all']['draft_exact'])+'/'+h(b['baseline_all']['cases'])+' constructed references and '+h(b['baseline_matched']['draft_exact'])+'/'+h(b['baseline_matched']['cases'])+' matched cases. Shared construction assumptions; incremental AI value is not established. Cloud model identifiers are not guaranteed immutable snapshots. Local manifest consistency does not authenticate provider origin. Independent review and release clearance remain outstanding.</p>'
    return page('FinExplainBench preliminary research report',body)


def render(st,case,plan,mode):
    st.write('Create a self-contained printable HTML report and companion JSON. No new AI calls. Downloads are explicit; nothing is written automatically.')
    kind=st.radio('Report type',['Financial case verification','Preliminary benchmark research'],key='reports_kind')
    if kind=='Preliminary benchmark research':
        try:b=load();doc=benchmark_html(b)
        except (ValueError,OSError,TypeError,KeyError,RecursionError):st.error('Benchmark aggregate missing or failed validation. No report generated.');return
        st.info('Includes both all-model and cloud-only results, model and scenario comparisons, intervals and limitations.')
        st.download_button('Download benchmark report HTML',doc,'benchmark_report.html','text/html')
        st.download_button('Download benchmark report JSON',enc(b),'benchmark_report.json','application/json');return
    sources=response_sources(mode)
    source=st.radio('Report source',sources,key='reports_source');raw=None;result=None
    if source=='Paste structured response':raw=st.text_area('Structured response JSON',max_chars=200000,key='reports_raw')
    if source=='Saved AI demo JSON':
        up=st.file_uploader('AI demonstration result JSON',type=['json'],key='reports_upload')
        if up:
            try:result=json_input(up.getvalue())
            except (ValueError,TypeError,UnicodeError,RecursionError):st.error('Invalid or oversized JSON export.')
    binding=(bundle_id(case,plan),source,raw,result)
    if st.button('Prepare report',type='primary',disabled=not(source=='Rules-only observations' or bool(raw) or result is not None)):
        st.session_state.pop('prepared_report',None)
        try:r=case_report(case,plan,source,raw=raw,demo_result=result);doc=case_html(r)
        except (ValueError,TypeError,KeyError,RecursionError):st.error('Cannot prepare report. Check active case, source and response identity.')
        else:st.session_state['prepared_report']=(binding,r,doc)
    saved=st.session_state.get('prepared_report')
    if not saved or saved[0]!=binding:st.info('Prepare a report for this exact selection. Older results are hidden.');return
    _,r,doc=saved;st.write('Case: '+r['case_id']);st.write('Verification status: '+r['trace']['status'])
    st.warning('Case report and companion JSON can contain financial information. Save and distribute only as authorized.')
    stem=report_stem(r)
    st.download_button('Download case report HTML',doc,stem+'.html','text/html')
    st.download_button('Download case report JSON',enc(r),stem+'.json','application/json')
