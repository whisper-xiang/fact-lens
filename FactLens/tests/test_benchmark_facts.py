import unittest
from scripts import benchmark_facts as bench


class FactQualityTest(unittest.TestCase):
    def setUp(self):
        self.e = dict(id='sample',topic='sky',core=[dict(id='color',url='https://example.org/a',anchor='blue')],pairs=[])
        self.d = dict(version_id='v',body_state='正文',url='https://example.org/a',text='blue sky')
        self.s = dict(claim=dict(version_id='v',start=0,end=4,quote='blue',statement='blue sky'))
        self.f = dict(fact_id='test',proposition='blue sky',kind='事实',supports=[self.s])
        self.b = dict(versions=[self.d],facts=[self.f],supports=[])
        self.r = dict(text='blue sky',grade='supported',atoms=['color'],groups=['blue'],note='')

    def score(self,stage=None):
        self.r['key']=bench.fingerprint(self.f)
        return bench.evaluate(self.e,self.b,[self.r],stage)['counts']

    def test_empty_output_is_not_a_pass(self):
        self.b['facts']=[]
        result=bench.evaluate(self.e,self.b,[])['counts']
        self.assertEqual(result['core'],1)
        self.assertEqual(result['hits'],0)
        self.assertEqual(bench.ratio(0,0),'—')

    def test_unsupported_cannot_count(self):
        self.assertEqual(self.score()['hits'],1)
        self.s['claim']['start']=-1
        result=self.score()
        self.assertEqual((result['hits'],result['correct'],result['outputs']),(0,0,1))

    def test_missing_anchor_and_stale_assessment(self):
        self.score()
        self.s['claim']['statement']='other'
        with self.assertRaises(ValueError):bench.evaluate(self.e,self.b,[self.r])
        self.e['core'][0]['anchor']='green'
        with self.assertRaises(ValueError):self.score()

    def test_repeated_core_is_one_hit(self):
        self.r['key']=bench.fingerprint(self.f)
        second=dict(self.f,proposition='sky is blue')
        self.b['facts'].append(second)
        labels=[self.r,dict(self.r,text=second['proposition'],key=bench.fingerprint(second))]
        m=bench.evaluate(self.e,self.b,labels)['counts']
        self.assertEqual((m['hits'],m['repeated'],m['duplicates'],m['merged']),(1,1,1,0))

    def test_unqualified_data(self):
        self.r.update(grade='incomplete',atoms=[],groups=[])
        m=self.score()
        self.assertEqual((m['incomplete'],m['correct'],m['outputs']),(1,0,1))

    def test_merge_and_split(self):
        m=bench.clustering([('x',1),('x',1),('x',2),('y',2)])
        self.assertEqual((m['duplicates'],m['merged'],m['false_merges'],m['predicted_pairs']),(3,1,1,2))

    def test_stage_flag_loss(self):
        self.e['baseline']=dict(propositions=[])
        m=self.score(dict(labels={'blue sky':'补检新增'}))
        self.assertEqual((m['novel'],m['ever_tp'],m['final_tp']),(1,1,0))

    def test_new_id_same_fact(self):
        self.e['baseline']=dict(propositions=['blue sky'])
        self.r['key']=bench.fingerprint(self.f)
        other=dict(self.f,proposition='sky is blue',change='全文新增候选')
        self.b['facts'].append(other)
        labels=[self.r,dict(self.r,text=other['proposition'],key=bench.fingerprint(other))]
        m=bench.evaluate(self.e,self.b,labels)['counts']
        self.assertEqual((m['novel'],m['final_pred'],m['final_tp']),(0,1,0))

    def test_pair_unknown_and_revocation(self):
        pair=dict(left='a',right='b',label='same')
        self.b['source_edges']=[dict(from_version='a',to_version='b',kind='正文相同',revoked=1)]
        self.assertEqual(bench.provenance_pairs(self.b,[pair])[0]['result'],'unknown')
        self.b['source_edges'][0]['revoked']=0
        self.assertEqual(bench.provenance_pairs(self.b,[pair])[0]['result'],'same')
