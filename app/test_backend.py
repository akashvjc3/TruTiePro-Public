import json
import unittest
from app.backend import SCENARIOS,demo,rules_only,verify_text

class BackendTests(unittest.TestCase):
    def test_all_scenarios(self):
        self.assertEqual(len(SCENARIOS),15)
        for scenario in SCENARIOS:
            for variant in (0,3,5):
                with self.subTest(scenario=scenario,variant=variant):
                    case,plan=demo(scenario,variant)
                    result=rules_only(case,plan)
                    self.assertIn(result['verification_status'],('ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP'))
                    self.assertEqual(verify_text(case,plan,json.dumps(result['response']))['status'],result['verification_status'])
    def test_wrong_case(self):
        case,plan=demo('MULTI')
        response=rules_only(case,plan)['response']; response['case_id']='WRONG'
        self.assertEqual(verify_text(case,plan,json.dumps(response))['status'],'INVALID_RESPONSE')
    def test_bad_json(self):
        case,plan=demo('AMOUNT')
        with self.assertRaises(ValueError): verify_text(case,plan,'{')
    def test_duplicate_json_key(self):
        case,plan=demo('AMOUNT')
        with self.assertRaises(ValueError): verify_text(case,plan,'{"case_id":"X","case_id":"Y"}')
    def test_determinism(self):
        self.assertEqual(demo('MULTI'),demo('MULTI'))
    def test_modified_amount(self):
        case,plan=demo('AMOUNT')
        response=rules_only(case,plan)['response']; response['claims'][0]['delta_minor']+=1
        self.assertNotIn(verify_text(case,plan,json.dumps(response))['status'],('ACCEPTED','ACCEPTED_WITH_EVIDENCE_GAP'))

if __name__=='__main__': unittest.main()
