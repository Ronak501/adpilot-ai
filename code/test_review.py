import json, uuid, unittest
from pathlib import Path
from unittest.mock import patch
import gemini
from main import run, requests

class ReviewTests(unittest.TestCase):
    def case(self,n):
        return run(next(q for q in requests if q['case_id']==f'case_{n}'))

    def test_dates_and_inventory(self):
        for n,expected in [(50,'signed'),(88,'defer'),(138,'signed'),(426,'defer'),(433,'Accelerated'),(459,'defer')]:
            trial=self.case(n)['plan']['comparisons_json'][-1]
            self.assertEqual(trial['selection'],expected)
            self.assertEqual(trial['feasible'],expected!='defer')

    def test_creative_veto(self):
        self.assertEqual(self.case(513)['plan']['allocations_json'],[])
        self.assertEqual(self.case(93)['plan']['allocations_json'][0]['ad_variant_id'],'ad_214')

    def test_routing(self):
        self.assertFalse(self.case(429)['plan']['allocations_json'])
        self.assertTrue(any(x['audit'] for x in self.case(382)['items']))

    def test_gemini_contract_and_replay(self):
        def fake(action,body):
            if action=='countTokens': return {'totalTokens':100}
            fields=body['generationConfig']['responseJsonSchema']['required']
            answer={k:'PASS' if k=='verdict' else 'test observation' for k in fields}
            return dict(usageMetadata=dict(promptTokenCount=100,totalTokenCount=130),
                candidates=[dict(content=dict(parts=[dict(text=json.dumps(answer))]))])
        folder=gemini.ROOT/'.adpilot'/uuid.uuid4().hex
        folder.mkdir(parents=True)
        self.addCleanup(folder.rmdir)
        self.addCleanup(lambda: [file.unlink() for file in folder.glob('*.json')])
        with patch.object(gemini,'CACHE',folder),patch.object(gemini,'post',side_effect=fake) as mock:
            reviewer=gemini.Reviewer(1)
            r=self.case(93)
            r['gemini']=reviewer.review(r)
            self.assertTrue(r['gemini']['media'])
            self.assertEqual(reviewer.evaluate_final(r)['verdict'],'PASS')
            self.assertTrue(any('inlineData' in part for c in mock.call_args_list for part in c.args[1]['contents'][0]['parts']))
            mock.reset_mock()
            self.assertEqual(gemini.Reviewer(0).review(r),r['gemini'])
            mock.assert_not_called()

    def test_budget_fail_closed(self):
        with patch.object(gemini,'post') as mock:
            with self.assertRaises(RuntimeError):
                gemini.Reviewer(0).call('missing',[{'text':'unseen request'}],{'reason':None})
            mock.assert_not_called()

if __name__=='__main__': unittest.main()
