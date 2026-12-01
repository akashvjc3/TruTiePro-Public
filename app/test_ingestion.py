import copy
import json
import unittest
from app.backend import SCENARIOS,demo,rules_only
from app.ingestion import from_json,from_csv,export_csv,csv_rows,bundle_id

def enc(obj): return json.dumps(obj).encode('utf-8')
def bundle(case,plan): return {'case':case,'assessment_plan':plan}

class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.case,self.plan=demo('MULTI')
    def test_json_all_scenarios(self):
        for scenario in SCENARIOS:
            for v in (0,3,5):
                c,p=demo(scenario,v)
                self.assertEqual(from_json(enc(bundle(c,p))),(c,p))
    def test_csv_all_scenarios(self):
        for scenario in SCENARIOS:
            for v in (0,3,5):
                c,p=demo(scenario,v)
                meta=bundle({k:x for k,x in c.items() if k not in ('source','target')},p)
                got=from_csv(export_csv(c['source']).encode(),export_csv(c['target']).encode(),enc(meta))
                self.assertEqual(got,(c,p))
                self.assertIn(rules_only(*got)['verification_status'],('ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP'))
    def test_custom_mapping(self):
        self.assertEqual(csv_rows(b'ID,Ref,Cents,CCY,Date,Account\nS1,R,100,USD,2026-01-01,00001\n',dict(zip(('id','reference','amount_minor','currency','date','account'),('ID','Ref','Cents','CCY','Date','Account'))))[0]['account'],'00001')
    def test_bad_amount(self):
        for value in ('1.00','1e2','NaN',' 100'):
            with self.assertRaises(ValueError): csv_rows(f'id,reference,amount_minor,currency,date,account\nS1,R,{value},USD,2026-01-01,A\n'.encode())
    def test_duplicate_header(self):
        with self.assertRaises(ValueError): csv_rows(b'id,id,amount_minor,currency,date,account\n')
    def test_wrong_width(self):
        with self.assertRaises(ValueError): csv_rows(b'id,reference,amount_minor,currency,date,account\nS1,R,100\n')
    def test_duplicate_keys(self):
        with self.assertRaises(ValueError): from_json(b'{"case":{},"case":{}}')
    def test_duplicate_id(self):
        self.case['target'][0]['id']=self.case['source'][0]['id']
        with self.assertRaises(ValueError): from_json(enc(bundle(self.case,self.plan)))
    def test_wrong_plan(self):
        self.plan['case_id']='wrong'
        with self.assertRaises(ValueError): from_json(enc(bundle(self.case,self.plan)))
    def test_missing_scope(self):
        self.plan['checks']=[]
        with self.assertRaises(ValueError): from_json(enc(bundle(self.case,self.plan)))
    def test_unsupported_currency(self):
        self.case['source'][0]['currency']='JPY'
        with self.assertRaises(ValueError): from_json(enc(bundle(self.case,self.plan)))
    def test_float_json_amount(self):
        self.case['source'][0]['amount_minor']=1.0
        with self.assertRaises(ValueError): from_json(enc(bundle(self.case,self.plan)))
    def test_size_limit(self):
        with self.assertRaises(ValueError): from_json(b' '*1048577)
    def test_metadata_no_replacement(self):
        with self.assertRaises(ValueError): from_csv(b'x',b'x',enc(bundle(self.case,self.plan)))
    def test_binding_changes(self):
        original=bundle_id(self.case,self.plan)
        self.case['source'][0]['amount_minor']+=1
        self.assertNotEqual(original,bundle_id(self.case,self.plan))
    def test_unknown_completeness_preserved(self):
        self.case['policy']['source_complete']=None
        self.assertIsNone(from_json(enc(bundle(self.case,self.plan)))[0]['policy']['source_complete'])

if __name__=='__main__': unittest.main()
