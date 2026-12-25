import os, tempfile, hashlib, unittest, time, sqlite3
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from fastapi.testclient import TestClient
from pydantic import ValidationError
from corpus import load_or_create,schedules
from semantics import Request,extract,render,quantity,MAX
from study import create_app
from analysis import inference,holm,read_database,participant_metrics
from randomization import schedule_sensitivity
from power import exact_p
import numpy as np

class TechnicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=load_or_create();cls.by_id={x['id']:x for x in cls.rows}
    def test_all_reference_fields(self):
        for row in self.rows:
            with self.subTest(id=row['id']):
                self.assertEqual(extract(Request.model_validate(row['request'])),row['expected'])
    def test_bad_values_and_calldata(self):
        r=self.rows[0]['request']
        for change in ({'amount_raw':'-1'},{'amount_raw':str(MAX+1)},{'decimals':37},{'party':'0x123'},{'calldata':'0xdeadbeef'},{'party':None}):
            with self.subTest(change=change),self.assertRaises(ValidationError):Request.model_validate({**r,**change})
    def test_maximum_and_decimal(self):
        self.assertEqual(quantity(123456,6),'0.123456')
        self.assertEqual(quantity(10**18,18),'1')
        self.assertEqual(quantity(0,18),'0')
    def test_permit_deadline_independent_from_persistence(self):
        row=next(x for x in self.rows if x['request']['family']=='permit' and int(x['request']['amount_raw'])>0)
        r=Request.model_validate(row['request']);a=extract(r)
        self.assertTrue(a['valid']);self.assertIn('until',a['persistence'])
        expired=Request.model_validate({**row['request'],'deadline':r.fixture_time-1})
        self.assertFalse(extract(expired)['valid'])
        bad_nonce=Request.model_validate({**row['request'],'nonce':r.expected_nonce+1})
        self.assertFalse(extract(bad_nonce)['valid'])
    def test_conditions(self):
        for row in self.rows:
            r=Request.model_validate(row['request']);b1,b2,p1,a1,a2=[render(r,c) for c in ('B1','B2','P1','A1','A2')]
            self.assertEqual(b1['technical'],p1['technical'])
            self.assertEqual(b2['caution'],p1['caution'])
            self.assertFalse(b1['caution']);self.assertEqual(render(r,'A3'),b2)
            if extract(r)['supported']:
                self.assertEqual(a1['explanation']['Persistence'],'')
                self.assertEqual(a2['explanation']['Asset consequence'],'')
            self.assertNotIn('risk',p1);self.assertNotIn('ground_truth_decision',p1)
    def test_schedules(self):
        for e,n,s in [('E2',8,6),('E3',6,3)]:
            plan=schedules(self.rows,e);self.assertEqual(len(plan),s)
            coverage=Counter()
            for schedule in plan:
                counts=Counter((x['condition'],self.by_id[x['scenario_id']]['risk']) for x in schedule)
                self.assertEqual(set(counts.values()),{n//2})
                self.assertEqual(len(schedule),3*n)
                self.assertEqual(len(set(x['scenario_id'] for x in schedule)),3*n)
                if e=='E2':self.assertEqual(len(set(x['scenario_id'][:-2] for x in schedule)),24)
                coverage.update((x['scenario_id'],x['condition']) for x in schedule)
            self.assertEqual(set(coverage.values()),{1})
    def test_inference_seeded(self):
        a=inference([1,0,1,-1],boot=100,perm=100)
        self.assertEqual(a,inference([1,0,1,-1],boot=100,perm=100))
        self.assertEqual(a['effect'],.25)
        b=[{'p':.01},{'p':.04}];holm(b);self.assertEqual([x['p_holm'] for x in b],[.02,.04])
    def test_exact_power_tail(self):
        self.assertAlmostEqual(exact_p(np.array([1,1,1,1])),.125)
        self.assertAlmostEqual(exact_p(np.array([-1,1,0])),1)
    def test_end_to_end_and_withdrawal(self):
        # Synthetic test-only inputs, never included in the benchmark or study data.
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'session.sqlite'
            invite='test-only-invite-123';hashed=hashlib.sha256(invite.encode()).hexdigest()
            with patch.dict(os.environ,{'STUDY_INVITE_HASHES':hashed}):
                payload=dict(experiment='E2',invite=invite,adult=True,consent=True,familiarity=0)
                c=TestClient(create_app(path,False));self.assertEqual(c.post('/join',json=payload).status_code,403)
                c=TestClient(create_app(path,True));self.assertEqual(c.post('/join',json=payload).status_code,200)
                self.assertEqual(c.post('/join',json=payload).status_code,409)
                st=c.get('/state').json()
                while st['stage']!='done':
                    if st['stage']=='attention':
                        st=c.post('/attention',json={'answer':'Blue' if 'Blue' in st['choices'] else 'Square'}).json()
                    elif st['stage']=='decision':
                        self.assertNotIn('risk',st['stimulus'])
                        payload=dict(index=st['index'],approve=False,elapsed_ms=1000,ready_timestamp=1000,decision_timestamp=2000,visibility_interruption=False)
                        resp=c.post('/decision',json=payload);self.assertEqual(resp.status_code,200,resp.text);st=resp.json()
                        self.assertEqual(c.post('/decision',json=payload).status_code,400)
                    else:
                        self.assertTrue(all('correct' not in q for q in st['questions']))
                        resp=c.post('/answers',json={'index':st['index'],'confidence':50,'answers':{q['key']:q['choices'][0] for q in st['questions']}});self.assertEqual(resp.status_code,200,resp.text);st=resp.json()
                self.assertEqual(c.get('/recall').status_code,403)
                with sqlite3.connect(path) as db:db.execute('UPDATE sessions SET started=?',(time.time()-5*86400,))
                st=c.get('/recall').json()
                while st['stage']=='recall':
                    resp=c.post('/recall',json={'index':st['index'],'answers':{q['key']:q['choices'][0] for q in st['questions']}});self.assertEqual(resp.status_code,200,resp.text);st=resp.json()
                self.assertEqual(st['stage'],'recall_done')
                trial,recall,exclude=read_database(path);self.assertEqual(len(trial),24);self.assertEqual(len(recall),8); pm=participant_metrics(trial); self.assertEqual(schedule_sensitivity(pm,trial,'M1','P1','B1',resamples=16)['schedule_p'],1)
                self.assertEqual(c.post('/withdraw').status_code,200)
                trial,recall,exclude=read_database(path);self.assertTrue(trial.empty);self.assertEqual(exclude.iloc[0].reason,'withdrawn')
if __name__=='__main__':unittest.main()
