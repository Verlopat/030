import unittest,random,json
from dataclasses import replace
from technical import evaluate,canonical,MAX
from technical_cases import cases,make_case,envelope
from external_cases import regression
class TechnicalEvaluationTests(unittest.TestCase):
    def test_stratified_reference(self):
        for c in cases(5):
            out=evaluate(c['raw'],c['snapshot'],c['intent'])
            self.assertEqual(out['decision'],c['expected'],c['id'])
            if c['effect'] is not None:self.assertEqual(out['effect'],c['effect'],c['id'])
    def test_adapted_regressions(self):
        self.assertTrue(all(x['pass'] for x in regression()))
    def test_canonical_json_order(self):
        c=make_case('approve','match',random.Random(1),'t')
        a=evaluate(c['raw'],c['snapshot'],c['intent'])
        raw=json.dumps(json.loads(c['raw']),indent=2)
        b=evaluate(raw,c['snapshot'],c['intent'])
        self.assertEqual(a,b)
    def test_binding_changes(self):
        c=make_case('permit','match',random.Random(2),'t')
        a=evaluate(c['raw'],c['snapshot'],c['intent'])
        b=evaluate(c['raw'],replace(c['snapshot'],block=124),c['intent'])
        self.assertNotEqual(a['binding']['snapshot_sha256'],b['binding']['snapshot_sha256'])
        d=evaluate(c['raw'],c['snapshot'],replace(c['intent'],max_deadline=MAX))
        self.assertNotEqual(a['binding']['intent_sha256'],d['binding']['intent_sha256'])
    def test_parser_fuzz(self):
        rng=random.Random(3);c=make_case('approve','match',rng,'t')
        for _ in range(5000):
            j=rng.randrange(len(c['raw']));raw=c['raw'][:j]+chr(rng.randrange(32,127))+c['raw'][j+1:]
            self.assertIn(evaluate(raw,c['snapshot'],c['intent'])['decision'],('ALLOW','DENY','UNKNOWN'))
        for x in ('[]','null','"foo"','{'+'x'*20000+'}','{"kind":"tx","kind":"typed"}','{"x":NaN}'):
            self.assertNotEqual(evaluate(x,c['snapshot'],c['intent'])['decision'],'ALLOW')
    def test_no_intent_independent(self):
        c=make_case('approve','wrong_party',random.Random(1),'t')
        self.assertEqual(evaluate(c['raw'],c['snapshot'],c['intent'])['decision'],'DENY')
        self.assertEqual(evaluate(c['raw'],c['snapshot'],c['intent'],'no_intent')['decision'],'ALLOW')
if __name__=='__main__':unittest.main()
