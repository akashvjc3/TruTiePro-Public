import unittest, json, tempfile
from pathlib import Path
from app import reports as r
from app.backend import demo, rules_only
from app.test_benchmark_dashboard import fixture
from app import benchmark_dashboard as d

class ReportTests(unittest.TestCase):
    def setUp(self): self.case,self.plan=demo('MULTI',3)
    def test_rules(self):
        a=r.case_report(self.case,self.plan,'Rules-only observations');self.assertEqual(a['trace']['status'],'ACCEPTED');self.assertIn('87744',r.case_html(a));self.assertIn('237877',r.case_html(a))
    def test_reject(self):
        a=rules_only(self.case,self.plan)['response'];a['claims'][0]['delta_minor']+=1
        x=r.case_report(self.case,self.plan,'Paste structured response',raw=json.dumps(a));self.assertEqual(x['trace']['status'],'REJECTED');self.assertIn('No accepted explanation released',r.case_html(x));self.assertNotIn('Accepted scoped observations:',r.case_html(x))
    def test_gap(self):
        c,p=demo('FX',0);a=r.case_report(c,p,'Rules-only observations');self.assertEqual(a['trace']['status'],'ACCEPTED_WITH_EVIDENCE_GAP');self.assertIn('missing evidence',r.case_html(a))
    def test_invalid_json(self):
        a=r.case_report(self.case,self.plan,'Paste structured response',raw='{');self.assertEqual(a['trace']['status'],'JSON_INVALID');self.assertIn('No accepted explanation released',r.case_html(a))
    def test_wrong_case(self):
        a=rules_only(self.case,self.plan)['response'];a['case_id']='wrong';x=r.case_report(self.case,self.plan,'Paste structured response',raw=json.dumps(a));self.assertEqual(x['trace']['status'],'INVALID_RESPONSE')
    def test_escape(self):
        self.assertNotIn('<script>',r.table(['<script>'],[['<img src=x onerror=alert(1)>']]));self.assertIn('&lt;img',r.table(['a'],[['<img>']]))
    def test_report_json(self):
        a=r.case_report(self.case,self.plan,'Rules-only observations');self.assertEqual(json.loads(r.enc(a))['bundle_sha256'],a['bundle_sha256']);self.assertFalse(a['public_release_authorized'])
    def test_benchmark(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);src=fixture(p/'research');d.export(src,p/'export');a=d.load(p/'export');doc=r.benchmark_html(a);self.assertIn('Three cloud models',doc);self.assertIn('GL_MAPPING',doc);self.assertIn('4,000 outputs',doc);self.assertIn('Independent human review pending',doc)
    def test_invalid_benchmark(self):
        self.assertRaises(ValueError,r.benchmark_html,{})
    def test_page_no_external_resources(self):
        doc=r.page('Test','<p>Body</p>');self.assertIn("default-src 'none'",doc);self.assertNotIn('<script',doc);self.assertNotIn('https://',doc)
