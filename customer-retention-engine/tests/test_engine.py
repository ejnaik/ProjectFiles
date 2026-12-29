"""Integration tests use the included trained artifacts, not mocked SHAP scores."""
import unittest
from unittest.mock import patch
import tempfile
import os
from pathlib import Path
import pandas as pd
from pydantic import ValidationError
from fastapi.testclient import TestClient
from retention.api import app
from retention.service import get_service,ScoreRequest
from retention.support import SupportSignals,simulate_logs,read_logs,feature_rows
from retention.config import BASE_FEATURES
from retention.model import top_metrics
from retention.agent import Draft
from retention.llm import LLMClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.exceptions import OutputParserException

class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service=get_service()
        cls.client=TestClient(app)

    def test_schema(self):
        with self.assertRaises(ValidationError):
            SupportSignals.model_validate({'sentiment':'bad','urgency':'low','issue_count':0,'billing':False,'reliability':False,'cancellation':False,'unresolved':False})

    def test_target_blind_simulator(self):
        d=pd.DataFrame([self.service.cases[1001].customer.model_dump()])
        a=simulate_logs(d.assign(Churn='Yes')); b=simulate_logs(d.assign(Churn='No'))
        self.assertEqual(a,b)
        self.assertNotIn('id',BASE_FEATURES)

    def test_missing_support(self):
        f,_=feature_rows([1],{})
        self.assertEqual(f.iloc[0].sum(),0)

    def test_asof_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'logs.csv'
            pd.DataFrame([{'id':1,'event_time':'2026-01-01','as_of':'2026-01-02','text':'pre'},
                          {'id':1,'event_time':'2026-01-03','as_of':'2026-01-02','text':'post'}]).to_csv(p,index=False)
            self.assertEqual(read_logs(p),{1:'pre'})

    def test_capacity(self):
        result=top_metrics([1,0,1,0,0],[.9,.8,.7,.2,.1],[1,2,3,4,5])
        self.assertEqual(result['contact_capacity'],1)
        self.assertEqual(result['recall_at_20'],.5)

    def test_shap_additivity(self):
        for model in ('tabular','augmented'):
            for cid in (1001,1003,1007):
                result,_=self.service.score(ScoreRequest(case=self.service.cases[cid],model=model))
                self.assertAlmostEqual(result['score'],result['reconstructed_probability'],places=5)

    def test_queue(self):
        q=self.client.get('/customers').json()
        self.assertEqual(len(q),12)
        self.assertEqual([x['score'] for x in q],sorted([x['score'] for x in q],reverse=True))
        self.assertEqual(self.client.get('/customers/999').status_code,404)

    def test_routes(self):
        for cid,expected in [(1001,'priority'),(1004,'review'),(1003,'monitor'),(1005,'monitor')]:
            result=self.service.plan(ScoreRequest(case=self.service.cases[cid]))['plan']
            self.assertEqual(result['route'],expected)
            self.assertFalse(result['executed'])
            if expected=='monitor':
                self.assertEqual(result['selected_policy'],'P07')
                self.assertEqual(result['discount_pct'],0)

    def test_cancel_policy(self):
        p=self.service.plan(ScoreRequest(case=self.service.cases[1010]))['plan']
        self.assertEqual(p['selected_policy'],'P06')
        self.assertEqual(p['discount_pct'],0)

    def test_discount_eligibility(self):
        for cid in (1001,1002,1005,1006,1003,1004,1010):
            p=self.service.plan(ScoreRequest(case=self.service.cases[cid]))['plan']
            self.assertNotIn('P03',[x['id'] for x in p['retrieved_policies']])
        case=self.service.cases[1007]
        row=self.service.row(case,'tabular',False).iloc[0].to_dict()
        from retention.retrieval import eligible
        policy=next(p for p in self.service.agent.playbook.docs if p['id']=='P03')
        self.assertTrue(eligible(policy,'high',row,True,70))
        self.assertFalse(eligible(policy,'high',row,True,None))

    def test_untrusted_llm_id_fails_closed(self):
        case=self.service.cases[1006]
        with patch('retention.agent.LLMClient') as client:
            client.return_value.structured.return_value=Draft(policy_id='P03',insight='Invalid offer attempt')
            p=self.service.plan(ScoreRequest(case=case,use_llm=True))['plan']
            self.assertNotEqual(p['selected_policy'],'P03')
            self.assertEqual(p['discount_pct'],0)
            self.assertIn('invalid',p['generation_engine'])

    def test_llm_valid_selection_mock(self):
        case=self.service.cases[1001]
        with patch('retention.agent.LLMClient') as client:
            client.return_value.structured.return_value=Draft(policy_id='P06',insight='Short tenure contributes to the risk score.')
            p=self.service.plan(ScoreRequest(case=case,use_llm=True))['plan']
            self.assertEqual(p['generation_engine'],'llm')
            self.assertEqual(p['selected_policy'],'P06')

    def test_langchain_structured_output(self):
        # Exercise the real ChatPromptTemplate -> model -> Pydantic parser chain,
        # with a fake model so the test uses no credentials or remote calls.
        fake = FakeListChatModel(responses=['{"policy_id":"P06","insight":"Short tenure raises modeled risk."}'])
        with patch.dict(os.environ, {'OPENAI_API_KEY':'test-only','LLM_MODEL':'fake'}):
            with patch.object(LLMClient, '_chat_model', return_value=fake):
                draft = LLMClient().structured(Draft, 'Return JSON.', {'drivers': ['tenure']})
                self.assertEqual(draft.policy_id, 'P06')
                self.assertIsInstance(draft, Draft)

    def test_langchain_parser_rejects_invalid_schema(self):
        fake = FakeListChatModel(responses=['{"policy_id":6,"insight":"Incorrect type."}'])
        with patch.dict(os.environ, {'OPENAI_API_KEY':'test-only','LLM_MODEL':'fake'}):
            with patch.object(LLMClient, '_chat_model', return_value=fake):
                with self.assertRaises(OutputParserException):
                    LLMClient().structured(Draft, 'Return JSON.', {})

    def test_monitor_route_never_calls_llm(self):
        for cid in (1003,1005):
            with patch('retention.agent.LLMClient') as client:
                plan = self.service.plan(ScoreRequest(case=self.service.cases[cid], use_llm=True))['plan']
                client.assert_not_called()
                self.assertEqual(plan['selected_policy'],'P07')
                self.assertEqual(plan['generation_engine'],'monitor template')

    def test_api(self):
        self.assertEqual(self.client.get('/health').status_code,200)
        case=self.client.get('/customers/1001').json()
        response=self.client.post('/retention-plan',json={'case':case})
        self.assertEqual(response.status_code,200)
        self.assertIn('drivers',response.json()['risk'])
        self.assertEqual(self.client.post('/score',json={'case':{'customer':{'id':1}}}).status_code,422)

if __name__=='__main__':unittest.main()
