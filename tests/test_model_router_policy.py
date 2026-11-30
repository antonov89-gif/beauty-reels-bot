import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'/'studio'))
import model_router as r

def candidate(name='particle', **changes):
    row={'id':name,'available':True,'quota':'available','billing':'verified_zero',
         'capabilities':{'tool_call':True,'vision':False},'limits':{'context':200000,'output':16000},
         'quality':{'intelligence':.8,'coding':.9,'agent':.7,'reliability':.6},'evidence':'synthetic test only'}
    row.update(changes);return row
class RouterPolicyTests(unittest.TestCase):
    def test_fail_closed_no_network_and_no_fake_cost(self):
        with patch.object(r.urllib.request,'build_opener',side_effect=AssertionError('network')):
            result=r.call('private','private',model='paid',max_retries=50)
        self.assertEqual(result['verdict'],'BLOCKED');self.assertIsNone(result['cost_usd']);self.assertEqual(result['attempts'],0)
    def test_rank_evidence_not_catalog_order(self):
        weak=candidate('weak',quality={'intelligence':.3,'coding':.3,'agent':.3,'reliability':.3})
        p=r.plan({'capabilities':['tool_call'],'complexity':5,'output_tokens':8192},[weak,candidate()])
        self.assertEqual(p['candidates'][0]['id'],'particle');self.assertGreater(p['timeout_seconds'],60);self.assertEqual(p['output_tokens'],8192);self.assertIsNone(p['cost_usd']);self.assertFalse(p['automatic_fallback'])
    def test_fail_closed_unknown_paid_kimi_and_capabilities(self):
        rows=[candidate('unknown',billing='unknown'),candidate('paid',billing='paid'),candidate('kimi-plus'),candidate('unverified',capabilities={}),candidate('noquota',quota='unknown')]
        p=r.plan({'capabilities':['vision']},rows)
        self.assertEqual(p['candidates'],[]);self.assertEqual(len(p['rejected']),5)
        self.assertIn('kimi_deferred_by_user',p['rejected'][2]['reasons'])
    def test_context_unknown_quality_and_duplicate_rejected(self):
        p=r.plan({'input_tokens':195000,'output_tokens':8192},[candidate(),candidate('noevidence',evidence='')])
        self.assertFalse(p['candidates'])
        with self.assertRaises(ValueError):r.plan({},[candidate(),candidate()])
    def test_explicit_subscription_is_advisory_only(self):
        p=r.plan({},[candidate('chatgpt',billing='existing_subscription_manual')])
        self.assertEqual(p['candidates'][0]['billing'],'existing_subscription_manual');self.assertIn('BLOCKED',p['execution'])
    def test_reject_nan_negative_or_boolean_weights(self):
        for value in (float('nan'),-1,True,11):
            with self.subTest(value=value),self.assertRaises(ValueError):r.plan({'quality_weights':{'coding':value}},[candidate()])
if __name__=='__main__':unittest.main()
