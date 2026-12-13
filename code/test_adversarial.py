"""Mutation, source-integrity and policy tests. No network access."""
import unittest
from copy import deepcopy
from unittest.mock import Mock
from audit import audit, schema
from engine import samples,requests,compare_ads,check_data_maturity,optimize_budget
from decision import wilson,combine_arm,placement_rules
from hybrid import enrich,alternatives
from main import run

def case(n):
    return run(next(q for q in requests if q['case_id']==f'case_{n}'))

class Mutations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean=run(samples[0])
    def setUp(self):
        self.r=deepcopy(self.clean)
        self.p=self.r['plan']

def mutation(name,change):
    def test(self):
        self.assertFalse(audit(self.r)[0])
        change(self.r,self.p)
        self.assertTrue(audit(self.r)[0])
    setattr(Mutations,'test_'+name,test)

mutation('wrong_case',lambda r,p:p.update(case_id='case_wrong'))
mutation('overspend',lambda r,p:p.update(unallocated_budget_usd=150))
mutation('negative_reserve',lambda r,p:p.update(unallocated_budget_usd=-1))
mutation('nonfinite',lambda r,p:p.update(unallocated_budget_usd=float('nan')))
mutation('subcent',lambda r,p:p['allocations_json'][0].update(allocation_usd=0.001))
mutation('duplicate',lambda r,p:p['allocations_json'].append(p['allocations_json'][0]))
mutation('market_swap',lambda r,p:p['allocations_json'][0].update(scope={'scope_id':'other'}))
mutation('unknown_ad',lambda r,p:p['allocations_json'][0].update(ad_variant_id='missing'))
mutation('invalid_metric_status',lambda r,p:p['decision_metrics_json'][0]['primary'].update(status='final-ish'))
mutation('missing_metrics',lambda r,p:p['decision_metrics_json'].pop())
mutation('fabricated_cost',lambda r,p:p['decision_metrics_json'][0]['primary'].update(value=0))
mutation('fabricated_rate',lambda r,p:p['decision_metrics_json'][0]['secondary'].update(value=110))
mutation('wrong_limit',lambda r,p:p['decision_metrics_json'][0]['secondary'].update(limit=99))
mutation('wrong_operator',lambda r,p:p['decision_metrics_json'][0]['secondary'].update(operator='>='))
mutation('wrong_objective',lambda r,p:p['decision_metrics_json'][0]['primary'].update(name='clicks'))
mutation('missing_evidence',lambda r,p:p.update(evidence_refs_json=[]))
mutation('fabricated_evidence',lambda r,p:p['evidence_refs_json'].append(dict(source_id='bogus',detail='claim')))
mutation('uncited_creative',lambda r,p:p['creative_recommendations_json'][0].update(ad_variant_id='ad_fake'))
mutation('fabricated_lift',lambda r,p:p.update(rationale='Guaranteed 90% improvement'))
mutation('wrong_arm',lambda r,p:p['comparisons_json'][0].update(arms=['A','B']))
mutation('lost_control',lambda r,p:p['comparisons_json'][0].update(held_fixed=[]))
mutation('no_switch_rule',lambda r,p:p['comparisons_json'][-1].pop('decision_rule'))
mutation('future_snapshot',lambda r,p:r['items'][0]['o'].update(reported_on='2100-01-01'))
mutation('invented_clicks',lambda r,p:r['items'][0]['d'].update(clicks=99999))
mutation('lost_trace',lambda r,p:r.update(trace=[]))
mutation('extra_column',lambda r,p:p.update(extra='unexpected'))

class Decisions(unittest.TestCase):
    def setUp(self):
        self.r=run(samples[0])
        self.q=self.r['q']
        self.x=next(x for x in self.r['items'] if x['amount'])
    def test_zero_conversions(self):
        self.x['o']['count']=0
        compare_ads(self.q,self.x)
        self.assertEqual(self.x['reason'],'Zero qualifying outcomes')
    def test_missing_report(self):
        self.x['g']={}
        compare_ads(self.q,self.x)
        self.assertIn('unavailable',self.x['reason'])
    def test_zero_denominator(self):
        self.x['g']['denominator']=0
        compare_ads(self.q,self.x)
        self.assertIsNone(self.x['metric']['secondary']['meets_limit'])
    def test_delayed_return(self):
        self.x['g']['settles_on']='2100-01-01'
        compare_ads(self.q,self.x)
        self.assertEqual(self.x['reason'],'Secondary metric partial_window')
    def test_minimum(self):
        self.q=dict(self.q,question='Require at least 999 confirmed outcomes')
        compare_ads(self.q,self.x)
        self.assertEqual(self.x['reason'],'Insufficient confirmed outcomes')
    def test_clicks_cannot_change_score(self):
        score=self.x['score']
        self.x['d']=dict(self.x['d'],clicks=1000000)
        compare_ads(self.q,self.x)
        self.assertEqual(self.x['score'],score)
    def test_invalid_fraction(self):
        with self.assertRaises(ValueError): optimize_budget(self.q,[],1.01)
    def test_zero_inventory(self):
        self.x['limits']=[dict(max_spend_usd=0,remaining_capacity=None)]
        compare_ads(self.q,self.x)
        self.assertEqual(self.x['reason'],'No approved capacity')
    def test_tied_cue_withholds(self):
        xs=[self.x,deepcopy(self.x)]
        placement_rules(dict(self.q,question='Placement approval requires the shipped creative to use unavailablecue.'),xs)
        self.assertTrue(all(not x['cleared'] for x in xs))
    def test_mixed_scope_no_pool(self):
        xs=[self.x,deepcopy(self.x)]
        xs[1]['s']['scope_id']='outside'
        self.assertIn('separate',combine_arm(xs))
    def test_signed_replaces_operational(self):
        self.assertEqual(case(164)['items'][0]['o']['count'],23)
    def test_latest_signed(self):
        self.assertEqual(case(323)['items'][0]['o']['count'],13)
    def test_combined_rate(self):
        self.assertAlmostEqual(case(161)['items'][1]['arm_summary']['rate'],5700/545)
    def test_clean_assignment(self):
        self.assertEqual(case(107)['items'][1]['arm_summary']['outcomes'],168)
    def test_locked_address(self):
        self.assertEqual(case(639)['left'],150)
    def test_crop_allowed(self):
        self.assertIn('76%',case(638)['plan']['rationale'])
    def test_bounded_pass(self):
        self.assertEqual(case(642)['items'][1]['amount'],140)
    def test_bounded_fail(self):
        self.assertEqual(case(643)['items'][1]['amount'],0)
    def test_uncertainty_shrinks(self):
        self.assertGreater(wilson(1,10)[1],wilson(100,1000)[1])
    def test_invalid_sample(self):
        self.assertIsNone(wilson(2,1))
    def test_scenarios_preserve_baseline(self):
        before=deepcopy(self.r)
        self.assertTrue(alternatives(self.r)['pending'])
        self.assertEqual(self.r,before)
    def test_gated_review(self):
        reviewer=Mock()
        reviewer.call.side_effect=[dict(tool='inventory',reason='signed quote'),dict(action='retain')]
        reviewer.inspect.return_value={'reference':'asset'}
        reviewer.evaluate_final.return_value=dict(verdict='REVIEW',reason='locked')
        r=enrich(self.r,reviewer,'v3')
        self.assertIn('fallback',r['gemini'])
        self.assertEqual(r['plan'],self.r['plan'])
        reviewer.inspect.assert_called()
    def test_text_only_routing(self):
        reviewer=Mock()
        reviewer.call.side_effect=[dict(tool='scenarios',reason='capacity'),dict(action='retain')]
        r=enrich(self.r,reviewer,'v2')
        self.assertEqual(r['gemini']['selection']['tool'],'scenarios')
        reviewer.inspect.assert_not_called()
        reviewer.evaluate_final.assert_not_called()
