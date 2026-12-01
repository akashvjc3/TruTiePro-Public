import json
import os
import unittest
from copy import deepcopy
from unittest.mock import Mock, patch
from app import security as s
from app.backend import demo, rules_only, verify_text
from app.ingestion import from_json
from app.live_ai import prepare, run
from app.reports import case_report, case_html
from app.evidence_explorer import trace


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.case,self.plan=demo('MULTI',3)
        self.env=patch.dict(os.environ,{'TRUTIEPRO_MODE':'local'})
        self.env.start(); self.addCleanup(self.env.stop)

    def test_local_pages(self):
        self.assertIn('AI explanation',s.pages())
        self.assertIn('Data workspace',s.pages())
        self.assertIn('Loaded case',s.data_modes())

    def test_unknown_mode_fails_closed(self):
        with patch.dict(os.environ,{'TRUTIEPRO_MODE':'typo'}):
            with self.assertRaises(ValueError): s.pages()
            with self.assertRaises(ValueError): s.require_live()

    def test_offline_pages(self):
        with patch.dict(os.environ,{'TRUTIEPRO_MODE':'offline-preview'}):
            self.assertTrue({'AI explanation','Data workspace','Verify a response'}.isdisjoint(s.pages()))
            self.assertEqual(s.data_modes(),['Synthetic demo'])
            self.assertIn('Benchmark analytics',s.pages())

    def test_offline_sources(self):
        with patch.dict(os.environ,{'TRUTIEPRO_MODE':'offline-preview'}):
            for mode in ('Synthetic demo','Loaded case'):
                self.assertEqual(s.response_sources(mode,last_live=True),['Rules-only observations'])

    def test_offline_blocks_all_live_calls(self):
        from app.live_ai import MODELS
        for provider in MODELS:
            request=prepare(self.case,self.plan,provider,'B')
            transport=Mock(side_effect=AssertionError('Network must not run'))
            meta=Mock(side_effect=AssertionError('Local metadata must not run'))
            with patch.dict(os.environ,{'TRUTIEPRO_MODE':'offline-preview'}):
                with self.assertRaises(ValueError): run(self.case,self.plan,request,True,transport,meta)
            transport.assert_not_called();meta.assert_not_called()

    def test_local_loaded_response_sources(self):
        self.assertEqual(s.response_sources('Loaded case',last_live=True),['Rules-only observations','Paste structured response'])

    def test_byte_limit_ascii(self):
        with self.assertRaises(ValueError): verify_text(self.case,self.plan,' '*200001)

    def test_byte_limit_multibyte(self):
        with self.assertRaises(ValueError): trace(self.case,self.plan,'é'*100001)

    def test_surrogate_in_input(self):
        c=deepcopy(self.case);c['source'][0]['reference']='\ud800'
        with self.assertRaises(ValueError): from_json(json.dumps({'case':c,'assessment_plan':self.plan}).encode())

    def test_report_escapes_untrusted_fields(self):
        r=case_report(self.case,self.plan,'Rules-only observations')
        r['case_id']='<img src=x onerror=alert(1)>'
        doc=case_html(r)
        self.assertNotIn('<img src=x',doc)
        self.assertIn('&lt;img',doc)
        self.assertIn("default-src 'none'",doc)

    def test_rejected_no_canonical_release(self):
        resp=rules_only(self.case,self.plan)['response'];resp['claims'][0]['delta_minor']+=1
        r=case_report(self.case,self.plan,'Paste structured response',raw=json.dumps(resp))
        self.assertEqual(r['trace']['status'],'REJECTED')
        self.assertNotIn('Accepted scoped observations:',case_html(r))

    def test_offline_rules_still_work(self):
        with patch.dict(os.environ,{'TRUTIEPRO_MODE':'offline-preview'}):
            for scenario,v,expected in [('MULTI',3,'ACCEPTED'),('FX',0,'ACCEPTED_WITH_EVIDENCE_GAP'),('MATCHED',0,'ACCEPTED')]:
                c,p=demo(scenario,v)
                self.assertEqual(case_report(c,p,'Rules-only observations')['trace']['status'],expected)
