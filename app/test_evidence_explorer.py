import json
import unittest
from copy import deepcopy
from app.backend import demo, rules_only, SCENARIOS
from app.evidence_explorer import inspect_evidence, trace, replay_demo
from app.live_ai import prepare

class EvidenceExplorerTests(unittest.TestCase):
    def setUp(self):
        self.c,self.p=demo('MULTI',3)
        self.r=rules_only(self.c,self.p)['response']
    def check(self,r=None): return trace(self.c,self.p,json.dumps(self.r if r is None else r))
    def export(self):
        q=prepare(self.c,self.p,'openai','B')
        return {**{k:v for k,v in q.items() if k not in ('body','url')},'raw_text':json.dumps(self.r),'normally_completed':True,'model_returned':q['model_requested'],'response_status':'SCHEMA_VALID','verification':{'status':'FAKE'}}
    def test_registry(self):
        reg=inspect_evidence(self.c,self.p)
        self.assertEqual(reg['M1']['record']['target_account'],'237877')
        self.assertEqual(reg['S1']['kind'],'source')
    def test_all_scenarios(self):
        for scenario in SCENARIOS:
            c,p=demo(scenario,0); r=rules_only(c,p)
            t=trace(c,p,json.dumps(r['response']))
            self.assertEqual(t['status'],r['verification_status'])
    def test_amount_difference(self):
        self.r['claims'][0]['delta_minor']=8774
        self.r['claims'][0]['expected_target_minor']=5280929
        t=self.check(); self.assertEqual(t['status'],'REJECTED')
        fields={x['field']:x for x in t['claims'][0]['fields']}
        self.assertEqual(fields['delta_minor']['computed'],'87744')
        self.assertEqual(fields['delta_minor']['comparison'],'DIFFERENT')
        self.assertEqual(fields['expected_target_minor']['comparison'],'DIFFERENT')
    def test_context_only(self):
        self.r['claims'][0]['evidence_refs'].append('R1')
        t=self.check(); self.assertEqual(t['status'],'ACCEPTED')
        link=next(x for x in t['claims'][0]['links'] if x['id']=='R1')
        self.assertTrue(link['contextual_citation']); self.assertFalse(link['direct_citation'])
    def test_unknown_ref(self):
        self.r['claims'][0]['evidence_refs'].append('BOGUS')
        t=self.check(); self.assertEqual(t['status'],'REJECTED')
        self.assertFalse(next(x for x in t['claims'][0]['links'] if x['id']=='BOGUS')['exists'])
    def test_invalid_json(self):
        self.assertEqual(trace(self.c,self.p,'{')['status'],'JSON_INVALID')
    def test_invalid_schema(self):
        t=self.check({}); self.assertEqual(t['status'],'INVALID_RESPONSE'); self.assertEqual(t['claims'],[])
    def test_replay_ignores_export_report(self):
        self.assertEqual(replay_demo(self.c,self.p,self.export())['status'],'ACCEPTED')
    def test_wrong_case(self):
        c,p=demo('FX',0)
        with self.assertRaises(ValueError): replay_demo(c,p,self.export())
    def test_incomplete(self):
        r=self.export(); r['normally_completed']=False
        with self.assertRaises(ValueError): replay_demo(self.c,self.p,r)
    def test_no_mutation(self):
        before=deepcopy((self.c,self.p,self.r)); self.check(); self.assertEqual((self.c,self.p,self.r),before)
    def test_modified_request_hash(self):
        r=self.export(); r['body_sha256']='wrong'
        with self.assertRaises(ValueError): replay_demo(self.c,self.p,r)
