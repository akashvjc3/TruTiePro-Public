import copy
import unittest
from app.backend import demo, SCENARIOS
from app.reconciliation import inventory, run_workspace, matches_active

class ReconciliationTests(unittest.TestCase):
    def test_all_scenarios(self):
        for sc in SCENARIOS:
            for v in (0,3,5):
                with self.subTest(scenario=sc, variant=v):
                    c,p=demo(sc,v); result=run_workspace(c,p)
                    self.assertTrue(matches_active(result,c,p))
                    self.assertIn(result['verification']['status'], ('ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP'))
                    self.assertEqual(len(result['observations']),len(result['response']['claims']))
    def test_multi_discrepancy_not_resolved(self):
        c,p=demo('MULTI',3); result=run_workspace(c,p)
        self.assertEqual({x['observation'] for x in result['observations']},{'AMOUNT_MISMATCH','ACCOUNT_MISMATCH'})
        self.assertTrue(result['verification']['accepted'])
        self.assertFalse(result['verification']['reconciliation_resolved'])
    def test_fx_gap(self):
        c,p=demo('FX',0); result=run_workspace(c,p)
        self.assertEqual(result['verification']['status'],'ACCEPTED_WITH_EVIDENCE_GAP')
        self.assertFalse(result['verification']['reconciliation_resolved'])
    def test_inventory_currencies_separate(self):
        c={'source':[{'currency':'USD','amount_minor':100},{'currency':'EUR','amount_minor':-25}],
           'target':[{'currency':'USD','amount_minor':100}]}
        self.assertEqual(inventory(c),[{'currency':'EUR','source_count':1,'target_count':0,'source_minor':-25,'target_minor':0},
                                       {'currency':'USD','source_count':1,'target_count':1,'source_minor':100,'target_minor':100}])
    def test_empty_inventory(self):
        self.assertEqual(inventory({'source':[],'target':[]}),[])
    def test_changed_record_binding(self):
        c,p=demo('MULTI'); result=run_workspace(c,p); c['source'][0]['amount_minor']+=1
        self.assertFalse(matches_active(result,c,p))
    def test_changed_plan_binding(self):
        c,p=demo('MULTI'); result=run_workspace(c,p); p['checks'].pop()
        self.assertFalse(matches_active(result,c,p))
    def test_invalid_plan(self):
        c,p=demo('MULTI'); p['checks']=[]
        with self.assertRaises(ValueError): run_workspace(c,p)
    def test_no_input_mutation(self):
        c,p=demo('MULTI'); before=copy.deepcopy((c,p)); run_workspace(c,p)
        self.assertEqual(before,(c,p))

if __name__=='__main__': unittest.main()
