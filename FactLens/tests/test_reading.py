import unittest
import factlens.search.atoms as atoms
import factlens.search.reading as reading
import factlens.search.steps as steps
import factlens.queue.jobs as jobs
import factlens.model.ark as ark
from tests.test_factsearch import Isolated

class Quantities(unittest.TestCase):
    def test_fraction_range(self):
        raw='The agency changed the ratio by 1/8 percentage point to 2 to 2-3/8 percent.'
        self.assertEqual([x['display'] for x in reading.measures(raw)],['0.125个百分点','2%至2.375%'])
        doc={'text':'abc'+raw}
        model=dict(line=1,subject='机构',action='调整',type='数据',quote=raw,text='该机构将比例调整0.125个百分点至2%至2.375%')
        ok=atoms.validate(model,[(3,raw,None)],doc)
        self.assertIsNotNone(ok)
        self.assertEqual(doc['text'][ok['start']:ok['end']],raw)
        for bad in ['比例调整0.125%','比例调整为2%至2.38%','比例调整为2.375%至2%']:
            self.assertIsNone(atoms.validate(dict(model,text=bad),[(3,raw,None)],doc))

    def test_no_rounding(self):
        for text in ['1/3 percent','1/0 percentage point','2026-12-18','10/20/2020']:
            self.assertEqual(reading.normalized(text),text)
        self.assertEqual(reading.normalized('6-8 percent'),'6%至8%')
        self.assertFalse(reading.matches('3%','-3 percent'))
        self.assertEqual(reading.normalized('-1/2 percent'),'-0.5%')

class ReadingTest(Isolated):
    def test_late_result_and_cache(self):
        text='\n'.join(['公共交通通知']*80+['交通部门决定下周恢复晚间运营。'])
        doc=steps.adapt(dict(url='https://example.org/notice',text=text),'test')
        def call(prompt,payload,limit):
            line=payload['documents'][0]['lines'][81]
            return dict(items=[dict(doc=1,line=81,quote=line,text=line,subject='交通部门',action='恢复',type='事实')])
        for i in range(2):
            atoms.extract([doc],dict(topic='交通',queries=['交通']),call if not i else self.fail,lambda _:None)
            self.assertEqual(doc['atoms'][0]['start'],text.rindex('交通部门'))
            self.assertEqual(doc['unread'],[])
            self.assertEqual(doc['reading']['cached'],bool(i))

    def test_partial_not_cached(self):
        text=('第一期研究记录。'*30+'\n')*200
        doc=steps.adapt(dict(url='https://example.org/data',text=text),'test')
        n=0
        def call(*args):
            nonlocal n
            n+=1
            if n>1:raise ark.Failure('预算不足')
            return dict(items=[])
        atoms.extract([doc],dict(topic='记录',queries=['记录']),call,lambda _:None)
        self.assertGreater(n,1)
        self.assertFalse(doc['reading']['complete'])
        self.assertTrue(doc['unread'])
        self.assertFalse(jobs.query('select * from extract_cache'))
        self.assertGreater(reading.summary([doc])['unread'],0)

    def test_archive_reread(self):
        import os
        import factlens.library.library as library
        import factlens.search.factsearch as factsearch
        import factlens.search.relate as relate
        import factlens.search.news as news
        from unittest.mock import patch
        text='市政部门决定恢复供水。'
        d=steps.adapt(dict(text=text,url='https://example.org/x'),'test')
        d['atoms']=[]
        b=relate.analyze([d],dict(q='供水'))
        b['queries']=['供水']
        old=library.save_bundle('original',b,False,0,0,0,0)
        body=dict(q='供水',reread_snapshot=old,max_model_requests=4)
        def model(prompt,*args):
            if prompt==atoms.PROMPT:
                return dict(items=[dict(doc=1,line=1,quote=text,text=text,subject='市政部门',action='恢复',type='事实')])
            if prompt==reading.FOCUS:return dict(keep=[1])
            self.fail('unexpected call')
        with patch.dict(os.environ,FACTLENS_OFFLINE='0',ARK_API_KEY='mock',ARK_MODEL_ID='mock'),patch.object(ark,'model',side_effect=model),patch.object(news,'discover') as discovery:
            uid=jobs.start_search(body,'review')['id']
            self.assertEqual(factsearch.execute(uid),'ok')
            view=jobs.search_view(uid)
            self.assertEqual(view['parent_snapshot'],old)
            self.assertEqual(library.snapshot_facts(view['snapshot_id'])['recall']['added'],1)
            self.assertFalse(library.snapshot_facts(old)['facts'])
            discovery.assert_not_called()
        with self.assertRaises(ValueError):jobs.start_search(dict(body,q='不同主题'),'other')
