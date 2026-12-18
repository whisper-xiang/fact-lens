import copy,os
from unittest.mock import patch
import factlens.model.ark as ark
import factlens.search.atoms as atoms
import factlens.search.channels as channels
import factlens.search.factsearch as factsearch
import factlens.search.followup as followup
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.search.news as news
import factlens.search.semantic as semantic
import factlens.search.steps as steps
from tests.test_factsearch import Isolated
from tests.test_provenance import analyse,doc

def page(url,text):
    return steps.adapt(dict(url=url,text=text,title='供水通知',published='2026-11-04'),'test')

class FollowupTest(Isolated):
    def test_budget_disabled_and_failure(self):
        b=analyse(doc('a.org','今日水位已经上升。'))
        plan=dict(topic='水位',languages=['zh'],window={})
        def bad(*args,**kw):raise ark.Failure('failed')
        for budget,limit,msg in [(2,4,'剩余预算'),(4,0,'渠道预算'),(4,4,'补检失败')]:
            x=followup.run(b,plan,dict(max_requests=limit),'test',bad,lambda _:None,lambda:budget)
            self.assertIn(msg,x['followup']['state'])
            self.assertEqual(b['facts'],x['facts'])
        with self.assertRaises(jobs.Cancelled):
            followup.run(b,plan,{},'test',lambda *a,**k:(_ for _ in ()).throw(jobs.Cancelled()),lambda _:None,lambda:4)

    def test_no_duplicate_or_summary(self):
        b=analyse(doc('a.org','今日水位已经上升。'))
        plan=dict(topic='水位',languages=['zh'],window={})
        def acquire(records,p):
            self.assertEqual(len(records),1)
            return [dict(records[0],body_state='摘要')],0
        with patch.object(ark,'annotations',return_value=([dict(url='https://a.org/item?utm_source=x'),dict(url='https://b.org/story')],['abc'])),patch.object(news,'acquire',side_effect=acquire):
            fresh,a=followup.discover(b,plan,{},'x',lambda *a,**k:[],lambda _:None)
        self.assertFalse(fresh)
        self.assertEqual(a['queries'],['abc'])

    def test_gap_conditions(self):
        a=doc('a.org','今天水位继续上升。')
        b=doc('b.org','今天水位没有上升。')
        b['atoms'][0]['polarity']='否定'
        x=analyse(a,b)
        gaps=followup.inspect(x,dict(incident_region='甲地'))
        self.assertIn(followup.LOCAL,gaps)
        self.assertIn(followup.CONFLICT,gaps)
        x['versions'][0].update(region='甲地',region_basis='出版地')
        gaps=followup.inspect(x,dict(incident_region='甲地'))
        self.assertNotIn(followup.LOCAL,gaps)
        self.assertNotIn(followup.GLOBAL,gaps)

    def test_protected_and_qualified(self):
        x=analyse(doc('a.org','暂时没有回复采访。','尚未回应置评请求'),doc('b.org','至今并无公开评论。','截至周三未公开评论'))
        for f in x['facts']:f['polarity']='否定'
        self.assertFalse(semantic.compatible(*x['facts']))
        self.assertEqual(len(x['facts']),2)
        for f in x['facts']:f['polarity']='肯定'
        semantic.merge(x,lambda *_:dict(groups=[dict(ids=[1,2],lead=2)]),protected={f['fact_id'] for f in x['facts']})
        self.assertEqual(len(x['facts']),2)

    def test_pipeline(self):
        original=page('https://a.org/first','一号水厂发布供水通知。')
        added=page('https://b.gov/next','二号水厂公告当天恢复供水。')
        added['title']='恢复供水公告'
        def model(prompt,material,limit,**kw):
            if prompt==news.PLAN:return dict(queries={'zh':'供水'})
            if prompt==followup.PROMPT:
                self.assertIn(followup.PRIMARY,material['gaps'])
                self.assertTrue(kw['web'])
                return [dict(content=[dict(annotations=[dict(type='url_citation',url=added['url'],title=added['title'])])])]
            if prompt.startswith(atoms.PROMPT):
                text=material['documents'][0]['lines'][1]
                return dict(items=[dict(doc=1,line=1,text=text,quote=text,subject=text[:4],action='发布',type='事实')])
            if prompt==semantic.PROMPT:return dict(groups=[])
            self.fail('unexpected request')
        with patch.dict(os.environ,FACTLENS_OFFLINE='0',ARK_API_KEY='mock',ARK_MODEL_ID='mock'),patch.object(ark,'model',side_effect=model),patch.object(news,'discover',return_value=([original],{})),patch.object(news,'acquire',side_effect=lambda records,p:([copy.deepcopy(added if records[0]['url']==added['url'] else original)],0)):
            for enabled in (True,False):
                job=jobs.start_search(dict(q='供水',followup=enabled,max_model_requests=6),str(enabled))
                self.assertEqual(factsearch.execute(job['id']),'ok')
                view=jobs.search_view(job['id'])
                data=library.snapshot_facts(view['snapshot_id'])
                self.assertLessEqual(view['budget']['spent'],6)
                if enabled:
                    self.assertEqual(data['followup']['added'],1)
                    self.assertNotIn(followup.PRIMARY,data['followup']['after'])
                    self.assertEqual(len(data['facts']),2)
                    self.assertEqual(library.fact_evidence(data['facts'][1]['id'],view['snapshot_id'])['items'][0]['round'],2)
                else:
                    self.assertIsNone(data['followup'])
                    self.assertEqual(len(data['facts']),1)
