import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import factlens.model.ark as ark
import factlens.research.comparisons as comparisons
import factlens.research.depth as depth
import factlens.queue.jobs as jobs
import factlens.research.prewrite as prewrite
import factlens.research.report as report
import factlens.research.studies as studies


class PrewriteTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,jobs,'DB',jobs.DB)
        jobs.DB=Path(tmp.name)/'test.db'
        jobs.init()
        doc=dict(title='农业研究',text='农业研究使用收购价格指数计算价格差额。',kind='正文',url='https://example.org/a')
        task=dict(title='价格指数',question='如何计算价格差额',terms=['价格指数'],need='收购价格',query='价格差额',hits=[0,1])
        self.x=dict(useLibrary=True,formatVersion=1,q='农业研究',questions=[task],
                    docs=[doc,dict(doc,text='农业研究使用零售价格指数计算价格差额。',url='https://example.org/b'),
                          dict(doc,url='https://example.org/mirror')])

    def test_resume_and_anchors(self):
        calls=[]
        def model(prompt,payload,*args):
            calls.append(prompt)
            if prompt==studies.PROMPT:
                return dict(cards=[dict(doc=r['doc'],items=[dict(type='方法',text='价格指数',refs=[1])]) for r in payload])
            if prompt==comparisons.PROMPT:
                return dict(links=[dict(a=1,b=2,type='口径不同',text='收购价格与零售价格的口径不同')])
            if prompt==depth.ATOMS:return dict(facts=[])
            self.writer=payload
            return dict(paragraphs=[])
        with patch.object(ark,'model',model):
            prewrite.prepare(self.x,[0],lambda s:None,lambda x:None)
            x=json.loads(json.dumps(self.x))
            report.write(x,lambda s:None,lambda x:None)
        self.assertEqual(calls[:3],[studies.PROMPT,comparisons.PROMPT,depth.ATOMS])
        self.assertEqual(len(calls),4)
        self.assertEqual(x['prewrite']['documents'],2)
        ids=self.writer['analysis']['comparisons'][0]['ids']
        self.assertEqual(ids,['1.0','2.0'])
        for i,k in enumerate(ids):self.assertEqual(self.writer['evidence'][k][2],x['docs'][i]['text'])
        jobs.query("insert into research(id,q,state) values ('sample','test','running')")
        jobs.save('sample',x)
        self.assertTrue(all('card' in d for d in prewrite.documents(x)))

    def test_supplement_and_limits(self):
        x=self.x
        x['questions']=[dict(x['questions'][0],query=f'收购价格{i}',hits=[]) for i in range(4)]
        req=prewrite.plan(x,[],[])['searches']
        self.assertEqual(len(req),2)
        new=dict(x['docs'][0],url='https://example.org/new',text='收购价格的原始统计表格')
        with patch.object(ark,'sogou',return_value=[x['docs'][0],new]):
            self.assertEqual(prewrite.supplement(x,req[0]),1)
            self.assertEqual(prewrite.supplement(x,req[0]),0)
        self.assertEqual(x['questions'][0]['hits'],[3])

    def test_failure_is_visible_and_not_retried(self):
        x=self.x
        x['questions'][0]['hits']=[]
        with patch.object(ark,'model',side_effect=ark.Failure),patch.object(ark,'sogou',side_effect=OSError) as search:
            for _ in range(2):prewrite.prepare(x,[0],lambda s:None,lambda x:None)
        self.assertEqual(search.call_count,1)
        self.assertEqual(x['prewrite']['searches'][0]['status'],'检索失败')
        self.assertTrue(x['prewrite']['notes'])

    def test_assign_once_and_reject_unanchored_pair(self):
        x=self.x
        x['questions'].append(dict(x['questions'][0],title='历史制度',need='历史制度',question='何时建立',terms=[]))
        pair=dict(kind='口径不同',reason='收购价格指数与零售价格指数',ids=['1.0','2.0'])
        plan=prewrite.plan(x,prewrite.documents(x),[pair,dict(pair,ids=['1.0','2.66'])])
        self.assertEqual([c['comparisons'] for c in plan['chapters']],[[pair],[]])
        self.assertEqual(plan['excerpts']['1.0']['quote'],x['docs'][0]['text'])
