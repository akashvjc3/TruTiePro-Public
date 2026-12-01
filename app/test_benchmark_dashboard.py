import json
import tempfile
import unittest
from pathlib import Path
from app import benchmark_dashboard as d


def block(n):
    return {'scheduled_jobs':n,'normally_completed':n,'schema_valid':n,'response_status_counts':{'SCHEMA_VALID':n},'candidate_status_counts':{'ACCEPTED':n},'strict_status_counts':{'ACCEPTED':n},'draft_content_exact':n,'accepted':n,'accepted_draft_exact':n,'responses_with_either_verdict':0,'responses_with_contradicted_claim':0,'responses_with_unverifiable_claim':0}


def fixture(root):
    a={'status':'PASS_OFFLINE_REPLAY_PENDING_INDEPENDENT_REVIEW','independent_review_complete':False,'public_accuracy_claims_authorized':False,'unique_archived_outputs':4000,'scheduled_jobs':4000,'distinct_cases':500,'all':block(4000),'by_provider':{p:block(1000) for p in d.PROVIDERS},'by_provider_condition':{p+'_'+q:block(500) for p in d.PROVIDERS for q in ('A','B')},'scenario_counts':dict(zip(d.SCENARIOS,[50,35,35,30,35,40,25,30,30,40,30,30,30,30,30])),'rules_only_all':{'cases':1000,'draft_exact':1000},'rules_only_matched_500':{'cases':500,'draft_exact':500}}
    a['by_scenario']={k:block(n*8) for k,n in a['scenario_counts'].items()}
    return source_files(root,a)


def source_files(root,a,boot=None):
    def stat(r):return dict(zip(('normally_completed','schema_valid','draft_exact','accepted','accepted_draft_exact','observed_flagged','strict_accepted'),[r[k] for k in ('n','valid','exact','accepted','accepted_exact','flagged','strict_accepted')]))
    g={'all':d.counts(a['all']),**{k:d.counts(v) for k,v in a['by_provider'].items()},**{k:d.counts(v) for k,v in a['by_provider_condition'].items()}}
    g['cloud_only']=d.add([g[p] for p in d.PROVIDERS if p!='ollama'])
    for q in ('A','B'):g['prompt_'+q]=d.add([g[p+'_'+q] for p in d.PROVIDERS])
    s={'status':'PRELIMINARY_STATISTICS_PENDING_INDEPENDENT_REVIEW','independent_review_complete':False,'public_accuracy_claims_authorized':False,'groups':{k:stat(v) for k,v in g.items()},'by_scenario':{k:stat(d.counts(v)) for k,v in a['by_scenario'].items()}}
    if boot is None:
        boot={'replicates':2000,'intervals':{k:{'estimate_pct_or_pp':v,'defined_replicates':2000,'percentile_95_interval':[v,v]} for k,v in [('all.draft_exact_pct',100),('all.acceptance_pct',100),('all.flagged_pct_schema_valid',0),('all.B_minus_A.draft_exact_pct',0),('all.B_minus_A.acceptance_pct',0)]}}
    def folder(name,files,bindings):
        p=root/'results'/name;p.mkdir(parents=True)
        for k,v in files.items(): (p/k).write_text(json.dumps(v),encoding='utf-8')
        (p/'manifest.json').write_text(json.dumps({'independent_review_complete':False,'freeze_sha256':'mock',**bindings,'output_hashes':{k:d.sha(p/k) for k in files}}),encoding='utf-8')
        return d.sha(p/'manifest.json')
    ah=folder('local_step9_audit',{'summary.json':a,'execution_history.json':{},'audit_rows.json':[{'private':'mock raw data'}]},{'frozen_git_commit':d.COMMIT})
    sh=folder('local_step9_statistics',{'summary.json':s,'bootstrap.json':boot,'diagnostics.json':{},'restricted_gl_mapping.json':{'private':'mock label'}},{'audit_manifest_sha256':ah})
    docs={k:'' for k in ('ARTICLE_EVIDENCE_PRELIMINARY.md','BENCHMARK_RESULTS_PRELIMINARY.md','EXECUTION_PROVENANCE.md','LIMITATIONS.md','RESEARCH_CLAIMS_REGISTER.md','RESEARCH_METHODOLOGY.md','TECHNICAL_ARCHITECTURE.md','UPDATED_PROJECT_PLAN.md','claims_register.json','restricted_review_selection.json')}
    docs['summary.json']={'public_release_authorized':False,'independent_accuracy_claims_authorized':False,'completed_review_assignments':0}
    folder('local_step10_documentation',docs,{'audit_manifest_sha256':ah,'statistics_manifest_sha256':sh})
    return root


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.source=fixture(self.root/'research');self.dest=self.root/'aggregate'
    def test_export_load(self):
        self.assertEqual(d.export(self.source,self.dest)['outputs'],4000);b=d.load(self.dest);self.assertEqual(b['groups']['cloud_only']['n'],3000);self.assertEqual(len(b['scenarios']),15)
    def test_source_tamper(self):
        (self.source/'results/local_step9_audit/audit_rows.json').write_text('[]');self.assertRaises(ValueError,d.export,self.source,self.dest)
    def test_export_tamper(self):
        d.export(self.source,self.dest);(self.dest/'benchmark_summary.json').write_text('{}');self.assertRaises(ValueError,d.load,self.dest)
    def test_no_raw_or_restricted_copy(self):
        d.export(self.source,self.dest);self.assertEqual({x.name for x in self.dest.iterdir()},{'manifest.json','benchmark_summary.json'});self.assertNotIn('mock raw data',(self.dest/'benchmark_summary.json').read_text());self.assertNotIn('mock label',(self.dest/'benchmark_summary.json').read_text())
    def test_no_overwrite(self):
        d.export(self.source,self.dest);self.assertRaises(FileExistsError,d.export,self.source,self.dest)
    def test_invalid_counts(self):
        r=d.counts(block(100));r['valid']=99;self.assertRaises(ValueError,d.validate_counts,r)
    def test_wrong_group_total(self):
        d.export(self.source,self.dest);b=d.load(self.dest);b['groups']['prompt_A']=d.counts(block(500));self.assertRaises(ValueError,d.validate_bundle,b)
    def test_denominators(self):
        r=d.counts(block(100));r.update(valid=80,exact=60,accepted=50,accepted_exact=50,flagged=20,strict_accepted=40,contradicted=10,unverifiable=15,json_invalid=20,incomplete=10,rejected=20);d.validate_counts(r);m=d.metrics(r);self.assertEqual(m['Flagged / valid (%)'],25);self.assertEqual(m['Acceptance (%)'],50);self.assertEqual(m['Accepted draft agreement (%)'],100)
    def test_interval_binding(self):
        d.export(self.source,self.dest);b=d.load(self.dest);b['intervals']['all.acceptance_pct']['estimate_pct_or_pp']=0;self.assertRaises(ValueError,d.validate_bundle,b)
    def test_csv(self):
        self.assertEqual(d.csv_bytes([{'Model':'qwen3:8b','Outputs':1000}]).decode().splitlines(),['Model,Outputs','qwen3:8b,1000'])
