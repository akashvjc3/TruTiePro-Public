import json
import os
import unittest
from copy import deepcopy
from unittest.mock import patch
from urllib.error import HTTPError
from app.backend import demo, rules_only
from app.live_ai import MODELS, prepare, run, result_matches
from trutiepro.finexplainbench_pilot import KEYS
from trutiepro.finexplainbench_step7c2 import simulate_raw

class LiveAITests(unittest.TestCase):
    def setUp(self):
        self.case,self.plan=demo('MULTI',3)
        self.text=json.dumps(rules_only(self.case,self.plan)['response'])
        self.calls=[]
        # These are local-mode tests with injected mock transports. Do not inherit
        # the launch mode of the shell running the suite. The separate security
        # tests explicitly exercise and enforce offline-preview restrictions.
        self.env=patch.dict(os.environ,{'TRUTIEPRO_MODE':'local',
                                       **{v:'mock-test-key' for v in KEYS.values()}})
        self.env.start(); self.addCleanup(self.env.stop)

    def mock(self, text=None, mismatch=False, incomplete=False):
        def transport(url,provider,key,body):
            self.calls.append((url,provider,body))
            raw=simulate_raw({'provider':provider,'model':MODELS[provider]},body)
            txt=self.text if text is None else text
            if provider=='openai':
                raw['output'][0]['content'][0]['text']=txt
                if mismatch: raw['model']='wrong'
                if incomplete: raw['status']='incomplete'
            elif provider=='anthropic':
                raw['content'][0]['text']=txt
                if mismatch: raw['model']='wrong'
                if incomplete: raw['stop_reason']='max_tokens'
            elif provider=='gemini':
                raw['candidates'][0]['content']['parts'][0]['text']=txt
                if mismatch: raw['modelVersion']='wrong'
                if incomplete: raw['candidates'][0]['finishReason']='MAX_TOKENS'
            else:
                raw['message']['content']=txt
                if mismatch: raw['model']='wrong'
                if incomplete: raw['done_reason']='length'
            return raw,{'x-request-id':'mock'}
        return transport

    def invoke(self, provider='openai',condition='B',**kwargs):
        q=prepare(self.case,self.plan,provider,condition)
        return run(self.case,self.plan,q,consent=True,transport=kwargs.pop('transport',self.mock()),local_metadata=lambda _: {'model_metadata':{'digest':'mock'}},**kwargs)

    def test_all_providers_both_prompts(self):
        for provider in MODELS:
            for cond in ('A','B'):
                with self.subTest(provider=provider,cond=cond):
                    r=self.invoke(provider,cond)
                    self.assertEqual(r['response_status'],'SCHEMA_VALID')
                    self.assertEqual(r['verification']['status'],'ACCEPTED')
                    self.assertNotIn('mock-test-key',json.dumps(r))
                    self.assertTrue(result_matches(r,prepare(self.case,self.plan,provider,cond)))
        self.assertEqual(len(self.calls),8)

    def test_invalid_json_all_providers(self):
        for provider in MODELS:
            r=self.invoke(provider,transport=self.mock('```json\n{}\n```'))
            self.assertEqual(r['response_status'],'JSON_INVALID'); self.assertIsNone(r['verification'])
        self.assertEqual(len(self.calls),4)

    def test_invalid_schema(self):
        r=self.invoke(transport=self.mock('{}'))
        self.assertEqual(r['response_status'],'SCHEMA_INVALID'); self.assertIsNone(r['verification'])

    def test_wrong_amount_rejected(self):
        response=json.loads(self.text); response['claims'][0]['delta_minor']+=1
        r=self.invoke(transport=self.mock(json.dumps(response)))
        self.assertEqual(r['verification']['status'],'REJECTED')

    def test_model_mismatch_all_providers(self):
        for provider in MODELS:
            r=self.invoke(provider,transport=self.mock(mismatch=True))
            self.assertEqual(r['response_status'],'MODEL_ID_MISMATCH'); self.assertIsNone(r['verification'])

    def test_incomplete_all_providers(self):
        for provider in MODELS:
            r=self.invoke(provider,transport=self.mock(incomplete=True))
            self.assertEqual(r['response_status'],'NONCOMPLETE_GENERATION'); self.assertIsNone(r['verification'])

    def test_http_error_no_retry(self):
        def fail(*args):
            self.calls.append(args)
            raise HTTPError('https://example.invalid/mock-secret',503,'mock-secret',{},None)
        r=self.invoke(transport=fail)
        self.assertEqual(r['response_status'],'GENERATION_OR_PROCESSING_FAILED')
        self.assertEqual(r['error']['http_status'],503); self.assertEqual(len(self.calls),1)
        self.assertNotIn('mock-secret',json.dumps(r)); self.assertIsNone(r['verification'])

    def test_explicit_consent(self):
        q=prepare(self.case,self.plan,'openai','A')
        with self.assertRaises(ValueError): run(self.case,self.plan,q,transport=self.mock())
        self.assertEqual(self.calls,[])

    def test_tampered_request(self):
        q=prepare(self.case,self.plan,'openai','A'); q['url']='https://example.invalid'
        with self.assertRaises(ValueError): run(self.case,self.plan,q,True,self.mock())
        self.assertEqual(self.calls,[])

    def test_tampered_demo(self):
        case=deepcopy(self.case); case['source'][0]['amount_minor']+=1
        with self.assertRaises(ValueError): prepare(case,self.plan,'openai','A')

    def test_missing_key(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':''}):
            with self.assertRaises(ValueError): self.invoke()
        self.assertEqual(self.calls,[])

    def test_stale_result(self):
        r=self.invoke()
        self.assertFalse(result_matches(r,prepare(self.case,self.plan,'openai','A')))
        self.assertFalse(result_matches(r,prepare(self.case,self.plan,'gemini','B')))
        c,p=demo('FX',0)
        self.assertFalse(result_matches(r,prepare(c,p,'openai','B')))

    def test_local_preflight_failure(self):
        def fail(_): raise OSError('sensitive error body')
        q=prepare(self.case,self.plan,'ollama','B')
        r=run(self.case,self.plan,q,True,self.mock(),fail)
        self.assertEqual(r['response_status'],'PREFLIGHT_FAILED'); self.assertFalse(r['generation_attempted'])
        self.assertEqual(self.calls,[])
