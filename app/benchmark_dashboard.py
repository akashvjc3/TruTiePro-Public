"""Step 11F: local, aggregate-only dashboard. No generation or publication."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from datetime import datetime, timezone
from trutiepro.claim_validation import parse_json

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'results/local_benchmark_dashboard'
COMMIT = '1ae3d24c18fc9497f5abb20a9f236b5107d98cab'
PROVIDERS = {'ollama':'qwen3:8b','openai':'gpt-6.2-sol','anthropic':'claude-sonnet-5-5','gemini':'gemini-4-argon'}
SCENARIOS = ('AMOUNT','CUTOFF','DUPLICATE_TARGET','ETL','FX','GL_MAPPING','MANY_TO_MANY','MATCHED','MISSING_SOURCE','MISSING_TARGET','MULTI','ONE_TO_MANY','PARTIAL','TOLERANCE','TRANSFORM')
FIELDS = ('n','valid','exact','accepted','accepted_exact','flagged','strict_accepted','contradicted','unverifiable','json_invalid','schema_invalid','gap','incomplete','rejected')
STATUS = 'PRELIMINARY_AUTOMATED_FINDINGS_PENDING_INDEPENDENT_REVIEW'

def require(ok, msg):
    if not ok: raise ValueError(msg)

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def read(path): return parse_json(path.read_text(encoding='utf-8'))
def pct(n,d): return 100*n/d if d else None

def verify_manifest(folder, expected):
    m=read(folder/'manifest.json')
    require(m['independent_review_complete'] is False and set(m['output_hashes'])==set(expected),'Unexpected source manifest inventory or review status')
    for name,digest in m['output_hashes'].items():
        require(sha(folder/name)==digest,'Source artifact hash mismatch: '+name)
    return m

def validate_counts(r):
    require(set(r)==set(FIELDS) and all(type(v) is int and v>=0 for v in r.values()),'Invalid dashboard counts')
    n,v,x,a,ae,f,s,c,u,j,k,g,i,b=(r[k] for k in FIELDS)
    require(n>0 and v+j+k==n and a+b+i==v and g<=a and ae<=min(a,x) and x<=v and a<=v and s<=v and max(c,u)<=f<=min(v,c+u),'Inconsistent counts')
    require(a+x-ae<=n,'Inconsistent agreement counts')
    return r

def counts(a):
    status=a['response_status_counts']; cand=a['candidate_status_counts']; strict=a['strict_status_counts']
    require(a['scheduled_jobs']==a['normally_completed'],'Unexpected noncompletion')
    return validate_counts(dict(zip(FIELDS,(a['normally_completed'],a['schema_valid'],a['draft_content_exact'],a['accepted'],a['accepted_draft_exact'],a['responses_with_either_verdict'],strict.get('ACCEPTED',0)+strict.get('ACCEPTED_WITH_EVIDENCE_GAP',0),a['responses_with_contradicted_claim'],a['responses_with_unverifiable_claim'],status.get('JSON_INVALID',0),status.get('SCHEMA_INVALID',0),cand.get('ACCEPTED_WITH_EVIDENCE_GAP',0),cand.get('INCOMPLETE',0),cand.get('REJECTED',0)))))

def add(rows): return {k:sum(r[k] for r in rows) for k in FIELDS}

def stat_match(r,s):
    for k,sk in [('n','normally_completed'),('valid','schema_valid'),('exact','draft_exact'),('accepted','accepted'),('accepted_exact','accepted_draft_exact'),('flagged','observed_flagged'),('strict_accepted','strict_accepted')]:
        require(r[k]==s[sk],'Audit/statistics count disagreement: '+sk)

def baseline(a,n):
    r={'cases':a['cases'],'draft_exact':a['draft_exact']}
    require(r=={'cases':n,'draft_exact':n},'Unexpected deterministic comparator result')
    return r

def validate_bundle(b):
    require(set(b)=={'status','frozen_git_commit','independent_review_complete','public_release_authorized','cases','dataset_cases','generation_date_utc','accounting_period','groups','scenarios','baseline_all','baseline_matched','intervals'},'Unexpected dashboard fields')
    require(b['status']==STATUS and b['frozen_git_commit']==COMMIT and b['independent_review_complete'] is False and b['public_release_authorized'] is False,'Unexpected dashboard identity or status')
    require(b['cases']==500 and b['dataset_cases']==1000 and b['generation_date_utc']=='2026-12-01' and b['accounting_period']=='2026-01','Unexpected design')
    groups=b['groups']; scen=b['scenarios']
    cells=[p+'_'+q for p in PROVIDERS for q in ('A','B')]
    require(set(groups)==set(['all','cloud_only','prompt_A','prompt_B',*PROVIDERS,*cells]) and set(scen)==set(SCENARIOS),'Unexpected group inventory')
    for r in [*groups.values(),*scen.values()]: validate_counts(r)
    require(groups['all']['n']==4000 and all(groups[k]['n']==500 for k in cells) and all(groups[p]['n']==1000 for p in PROVIDERS),'Unexpected output totals')
    for p in PROVIDERS: require(add([groups[p+'_A'],groups[p+'_B']])==groups[p],'Provider total mismatch')
    for q in ('A','B'): require(add([groups[p+'_'+q] for p in PROVIDERS])==groups['prompt_'+q],'Prompt total mismatch')
    require(add([groups[p] for p in PROVIDERS])==groups['all'] and add(scen.values())==groups['all'] and add([groups[p] for p in PROVIDERS if p!='ollama'])==groups['cloud_only'],'Aggregate total mismatch')
    require(all(r['n']%8==0 for r in scen.values()),'Scenario pairing mismatch')
    baseline(b['baseline_all'],1000);baseline(b['baseline_matched'],500)
    require(set(b['intervals'])=={'all.draft_exact_pct','all.acceptance_pct','all.flagged_pct_schema_valid','all.B_minus_A.draft_exact_pct','all.B_minus_A.acceptance_pct'},'Unexpected intervals')
    a=groups['all']; expected=[pct(a['exact'],a['n']),pct(a['accepted'],a['n']),pct(a['flagged'],a['valid']),pct(groups['prompt_B']['exact'],2000)-pct(groups['prompt_A']['exact'],2000),pct(groups['prompt_B']['accepted'],2000)-pct(groups['prompt_A']['accepted'],2000)]
    for key,est in zip(('all.draft_exact_pct','all.acceptance_pct','all.flagged_pct_schema_valid','all.B_minus_A.draft_exact_pct','all.B_minus_A.acceptance_pct'),expected):
        x=b['intervals'][key]; require(set(x)=={'estimate_pct_or_pp','defined_replicates','percentile_95_interval'},'Unexpected interval fields'); lo,hi=x['percentile_95_interval']; require(x['defined_replicates']==2000 and abs(x['estimate_pct_or_pp']-est)<0.001 and -100<=lo<=hi<=100,'Invalid interval')
    return b

def export(research, dest=DEST):
    ar=research/'results/local_step9_audit'; sr=research/'results/local_step9_statistics'; dr=research/'results/local_step10_documentation'
    am=verify_manifest(ar,{'audit_rows.json','execution_history.json','summary.json'})
    sm=verify_manifest(sr,{'summary.json','bootstrap.json','diagnostics.json','restricted_gl_mapping.json'})
    dm=verify_manifest(dr,{'ARTICLE_EVIDENCE_PRELIMINARY.md','BENCHMARK_RESULTS_PRELIMINARY.md','EXECUTION_PROVENANCE.md','LIMITATIONS.md','RESEARCH_CLAIMS_REGISTER.md','RESEARCH_METHODOLOGY.md','TECHNICAL_ARCHITECTURE.md','UPDATED_PROJECT_PLAN.md','claims_register.json','restricted_review_selection.json','summary.json'})
    ah,sh,dh=(sha(p/'manifest.json') for p in (ar,sr,dr))
    require(am['frozen_git_commit']==COMMIT and am['freeze_sha256']==sm['freeze_sha256']==dm['freeze_sha256'] and sm['audit_manifest_sha256']==dm['audit_manifest_sha256']==ah and dm['statistics_manifest_sha256']==sh,'Source manifest binding mismatch')
    a=read(ar/'summary.json'); s=read(sr/'summary.json'); boot=read(sr/'bootstrap.json'); doc=read(dr/'summary.json')
    require(a['status']=='PASS_OFFLINE_REPLAY_PENDING_INDEPENDENT_REVIEW' and s['status']=='PRELIMINARY_STATISTICS_PENDING_INDEPENDENT_REVIEW' and all(x['independent_review_complete'] is False and x['public_accuracy_claims_authorized'] is False for x in (a,s)),'Unexpected research status')
    require(doc['public_release_authorized'] is False and doc['independent_accuracy_claims_authorized'] is False and doc['completed_review_assignments']==0,'Unexpected documentation status')
    require(a['unique_archived_outputs']==a['scheduled_jobs']==4000 and a['distinct_cases']==500 and boot['replicates']==2000,'Unexpected design')
    groups={'all':counts(a['all']),**{k:counts(v) for k,v in a['by_provider'].items()},**{k:counts(v) for k,v in a['by_provider_condition'].items()}}
    groups['cloud_only']=add([groups[p] for p in PROVIDERS if p!='ollama'])
    for q in ('A','B'):groups['prompt_'+q]=add([groups[p+'_'+q] for p in PROVIDERS])
    scen={k:counts(v) for k,v in a['by_scenario'].items()}
    for k,r in groups.items():stat_match(r,s['groups'][k])
    for k,r in scen.items():stat_match(r,s['by_scenario'][k]);require(r['n']==8*a['scenario_counts'][k],'Scenario count mismatch')
    ikeys=('all.draft_exact_pct','all.acceptance_pct','all.flagged_pct_schema_valid','all.B_minus_A.draft_exact_pct','all.B_minus_A.acceptance_pct')
    intervals={k:{f:boot['intervals'][k][f] for f in ('estimate_pct_or_pp','defined_replicates','percentile_95_interval')} for k in ikeys}
    b=validate_bundle({'status':STATUS,'frozen_git_commit':COMMIT,'independent_review_complete':False,'public_release_authorized':False,'cases':500,'dataset_cases':1000,'generation_date_utc':'2026-12-01','accounting_period':'2026-01','groups':groups,'scenarios':scen,'baseline_all':baseline(a['rules_only_all'],1000),'baseline_matched':baseline(a['rules_only_matched_500'],500),'intervals':intervals})
    dest.mkdir(parents=True,exist_ok=False)
    file=dest/'benchmark_summary.json';file.write_text(json.dumps(b,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    (dest/'manifest.json').write_text(json.dumps({'created_at_utc':datetime.now(timezone.utc).isoformat(),'source_manifest_sha256':{'audit':ah,'statistics':sh,'documentation':dh},'benchmark_summary_sha256':sha(file),'exporter_sha256':sha(Path(__file__)),'public_release_authorized':False},indent=2)+'\n',encoding='utf-8')
    return {'status':STATUS,'outputs':4000,'cases':500,'scenarios':15,'providers':4,'actual_generation_requests':0,'destination':str(dest),'public_release_authorized':False}

def load(dest=DEST):
    m=read(dest/'manifest.json'); file=dest/'benchmark_summary.json'
    require(m['public_release_authorized'] is False and sha(file)==m['benchmark_summary_sha256'],'Dashboard integrity check failed')
    return validate_bundle(read(file))

def metrics(r):
    return {'Outputs':r['n'],'Valid structure (%)':pct(r['valid'],r['n']),'Draft agreement (%)':pct(r['exact'],r['n']),'Acceptance (%)':pct(r['accepted'],r['n']),'Flagged / valid (%)':pct(r['flagged'],r['valid']),'Accepted draft agreement (%)':pct(r['accepted_exact'],r['accepted'])}

def csv_bytes(rows):
    s=io.StringIO(); w=csv.DictWriter(s,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows);return s.getvalue().encode('utf-8')

def percentage_chart(st, df):
    import altair as alt
    label=df.index.name or 'Group'
    data=df.reset_index().melt(id_vars=label,var_name='Metric',value_name='Percent')
    chart=alt.Chart(data).mark_bar().encode(x=alt.X(label+':N',title=None,axis=alt.Axis(labelAngle=-30)),xOffset='Metric:N',y=alt.Y('Percent:Q',scale=alt.Scale(domain=[0,100],nice=False),axis=alt.Axis(values=[0,20,40,60,80,100]),title='Percent'),color=alt.Color('Metric:N',scale=alt.Scale(scheme='tableau10')),tooltip=[label+':N','Metric:N',alt.Tooltip('Percent:Q',format='.2f')]).properties(height=320)
    st.altair_chart(chart,width="stretch")

def render(st):
    import pandas as pd
    st.warning('Preliminary automated findings on synthetic data. Independent human review pending. Not approved for public release.')
    try: b=load()
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        st.error('Dashboard aggregate bundle missing or failed validation. Run the Step 11F export command. No substitute data displayed.');return
    st.caption('FinExplainBench • Actual generation: Dec 1, 2026 (UTC) • Simulated accounting period: Jan 2026 • Not a new model run')
    st.caption('500 distinct financial cases × 4 models × 2 prompts = 4,000 outputs. 1,000 cases in full synthetic dataset.')
    g=b['groups']; scope=st.radio('Model population',['All four models','Three cloud models'],horizontal=True)
    a=g['all' if scope=='All four models' else 'cloud_only']; n=a['n']
    cols=st.columns(4)
    for col,label,value in zip(cols,('Archived outputs','Flagged / valid','Accepted / all','Accepted draft agreement'),(f'{n:,}',f'{pct(a["flagged"],a["valid"]):.2f}%',f'{pct(a["accepted"],n):.2f}%',f'{pct(a["accepted_exact"],a["accepted"]):.2f}%')):col.metric(label,value)
    st.write(f'{a["flagged"]:,} of {a["valid"]:,} structurally valid responses contained a contradicted or unverifiable claim. {n-a["valid"]:,} invalid outputs were not semantically evaluated. {a["accepted"]:,} accepted; {a["gap"]:,} of those acknowledge missing evidence. {n-a["accepted"]:,} withheld.')
    st.caption('100% accepted draft agreement is agreement with constructed typed observations among accepted outputs, not independent accuracy. Filtering is not correction.')
    tab1,tab2,tab3,tab4=st.tabs(['Model comparison','Prompt comparison','Financial scenarios','Method and uncertainty'])
    chosen=list(PROVIDERS) if scope=='All four models' else [p for p in PROVIDERS if p!='ollama']
    with tab1:
        model_rows=[{'Model':PROVIDERS[p],**metrics(g[p])} for p in chosen]
        df=pd.DataFrame(model_rows).set_index('Model');percentage_chart(st,df[['Draft agreement (%)','Acceptance (%)','Flagged / valid (%)']]);st.dataframe(df.round(2));st.download_button('Download model comparison CSV',csv_bytes(model_rows),('benchmark_models_all_models.csv' if scope=='All four models' else 'benchmark_models_cloud_only.csv'),'text/csv')
    with tab2:
        st.caption('Paired by case and model. Rates use all 500 outputs per model/prompt except flagged / valid.')
        rows=[{'Model':PROVIDERS[p],**{q+' draft agreement (%)':pct(g[p+'_'+q]['exact'],500) for q in ('A','B')},**{q+' acceptance (%)':pct(g[p+'_'+q]['accepted'],500) for q in ('A','B')}} for p in chosen]
        df=pd.DataFrame(rows).set_index('Model');percentage_chart(st,df[['A draft agreement (%)','B draft agreement (%)']]);st.dataframe(df.round(2));st.download_button('Download prompt comparison CSV',csv_bytes(rows),('benchmark_prompts_all_models.csv' if scope=='All four models' else 'benchmark_prompts_cloud_only.csv'),'text/csv')
    with tab3:
        st.caption('Scenario results always include all four models; aggregate data does not support model × scenario filtering.')
        rows=[{'Scenario':k,**metrics(v)} for k,v in b['scenarios'].items()];df=pd.DataFrame(rows).set_index('Scenario');percentage_chart(st,df[['Draft agreement (%)','Acceptance (%)']]);st.dataframe(df.round(2))
        selected=st.selectbox('Inspect scenario',list(b['scenarios']));r=b['scenarios'][selected];st.write(f'{r["n"]//8} financial cases, {r["n"]} outputs; {r["accepted"]} accepted; {r["flagged"]} flagged of {r["valid"]} valid.')
        if selected=='GL_MAPPING': st.warning('GL mapping anomaly: investigate omissions and assessment design; do not treat all failures as independently established AI errors.')
        st.download_button('Download scenario comparison CSV',csv_bytes(rows),'benchmark_scenarios.csv','text/csv')
    with tab4:
        st.caption('Intervals below always cover all four models. 2,000 scenario-stratified paired case-cluster bootstrap replicates; conditional on observed synthetic design, not real-bank prevalence or independent accuracy.')
        st.dataframe([{'Metric':k,'Estimate (% or pp)':v['estimate_pct_or_pp'],'95% lower':v['percentile_95_interval'][0],'95% upper':v['percentile_95_interval'][1]} for k,v in b['intervals'].items()],hide_index=True)
        st.write(f'Strict policy accepted {a["strict_accepted"]:,}/{n:,}; contextual policy accepted {a["accepted"]:,}/{n:,}.')
        st.write('Rules-only comparator: 1,000/1,000 construction-reference matches; 500/500 on matched cases. Shared construction assumptions; no demonstrated incremental AI value over deterministic logic.')
        st.write('Manifest hashes validate local artifact consistency, not independent provider authenticity. Cloud model IDs are not immutable snapshots. Independent review and release clearance remain pending.')
    st.download_button('Download aggregate benchmark JSON',json.dumps(b,indent=2),'benchmark_summary.json','application/json')
    st.caption('Aggregate export only; no raw model outputs, transaction records, credentials or restricted review assignments included.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--export',action='store_true',required=True);p.add_argument('--research-root',type=Path,required=True);args=p.parse_args()
    try: print(json.dumps(export(args.research_root.resolve()),indent=2))
    except (ValueError,OSError,KeyError,TypeError,RecursionError) as e:p.exit(2,'Export blocked: '+str(e)+'\n')

if __name__=='__main__':main()
