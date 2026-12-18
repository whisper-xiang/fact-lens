from copy import deepcopy
import unittest
import factlens.search.ranking as ranking

def make(text,i,**fields):
    c=dict(version_id=str(i),start=0,end=len(text),quote=text)
    f=dict(fact_id=str(i),proposition=text,subject='项目组',action='发布',kind='事实',supports=[dict(claim=c)])
    f.update(fields)
    return f

def bundle(*facts):
    return dict(queries=['项目进度'],facts=list(facts),created='2026-05-09',fact_edges=[],
                versions=[dict(version_id=f['fact_id'],body_state='正文',text=f['proposition']) for f in facts])

class RankingTest(unittest.TestCase):
    def test_order_is_a_permutation_and_preserves_input(self):
        b=bundle(make('会议现场。',1),make('项目组决定暂停项目进度评审。',2),
                 make('项目进度可能调整。',3),make('项目进度调查。',4,kind='观点'))
        old=deepcopy(b)
        o=ranking.organize(b)
        self.assertEqual(o['core'],['2'])
        self.assertCountEqual(o['order'],['1','2','3','4'])
        self.assertEqual(o,ranking.organize(b))
        self.assertEqual(b,old)

    def test_event_date_not_publication(self):
        b=bundle(make('项目进度发布。',1,published='2026-05-09'),
                 make('项目进度调整。',2,period='2026-05-08'),
                 make('项目进度即将调整。',3,period='2026-05-20'),
                 make('项目进度有变化。',4,period='2025-05-08'))
        self.assertEqual(ranking.organize(b)['events'],['2'])

    def test_disputes_preserve_both_sides(self):
        b=bundle(make('项目进度达到65%。',1),make('项目进度达到75%。',2))
        b['fact_edges']=[dict(kind='冲突',from_fact='1',to_fact='2')]
        o=ranking.organize(b)
        self.assertEqual(o['issues'][0]['ids'],['1','2'])
        self.assertFalse(o['core'] or o['numbers'])
        self.assertEqual(len(o['order']),2)

    def test_incomparable_numbers(self):
        opts=dict(unit='件',metric='交付数',period='2026-05-07')
        b=bundle(make('交付10件',1,value='10',**opts),make('交付11件',2,value='11',**opts))
        self.assertTrue(ranking.organize(b)['issues'])
        b['facts'][1]['subject']='乙部门'
        self.assertFalse(ranking.organize(b)['issues'])

    def test_missing_evidence_and_gaps(self):
        b=bundle(make('项目进度完成。',1),make('项目进度公布。',2,status='已撤回'))
        b['versions'][0]['text']='不匹配'
        b['followup']=dict(after=['独立采访'])
        o=ranking.organize(b)
        self.assertFalse(o['core'])
        self.assertIn('独立采访',o['gaps'])

    def test_anonymous_and_copies(self):
        f=make('项目进度公布。',1)
        b=bundle(f)
        f['supports']*=10
        self.assertNotIn('多篇提及，独立性待核',ranking.organize(b)['info']['1']['reasons'])
        f['supports'][0]['trace']=dict(kind='匿名消息')
        self.assertFalse(ranking.organize(b)['core'])
