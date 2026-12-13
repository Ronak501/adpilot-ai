import unittest
from main import run, samples, requests, benchmark, validate_plan
from engine import check_data_maturity

class TestAgent(unittest.TestCase):
    def setUp(self):
        self.state=run(samples[0])
        self.plan=self.state['plan']

    def test_worked_allocations(self):
        self.assertTrue(all(benchmark().values()))

    def test_invalid_budget(self):
        self.plan['allocations_json'][0]['allocation_usd']+=100
        self.assertFalse(validate_plan(self.state)['checks']['Budget'])

    def test_false_source(self):
        self.plan['evidence_refs_json'][0]['source_id']='not-a-record'
        self.assertFalse(validate_plan(self.state)['checks']['Source records'])

    def test_wrong_metric(self):
        self.plan['decision_metrics_json'][0]['primary']['value']=123456
        self.assertFalse(validate_plan(self.state)['checks']['Metrics'])

    def test_missing_media_claim(self):
        self.plan['creative_recommendations_json']=[]
        self.assertFalse(validate_plan(self.state)['checks']['Creative reference'])

    def test_unsupported_finding(self):
        self.plan['comparisons_json'][0]['finding']='Guaranteed 10x lift'
        self.assertFalse(validate_plan(self.state)['checks']['Recorded comparisons'])

    def test_pending(self):
        self.assertEqual(check_data_maturity(dict(settles_on='2099-01-01',count=10),samples[0],'count'),'partial_window')
        self.assertTrue(any(x['reason'].endswith('pending') and not x['amount'] for x in self.state['items']))

    def test_guardrail(self):
        bad=next(x for x in self.state['items'] if x['reason']=='Outside secondary limit')
        bad['amount']=1
        self.assertFalse(validate_plan(self.state)['checks']['Secondary limit'])

    def test_zero_ceiling(self):
        for q in requests[::20]:
            self.assertFalse(run(q,0)['plan']['allocations_json'])

    def test_unprofitable(self):
        self.assertTrue(any(not run(q)['plan']['allocations_json'] for q in requests if q['objective']=='net_value'))

if __name__=='__main__': unittest.main()
