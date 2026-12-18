import os
from unittest.mock import patch
import factlens.model.ark as ark
import factlens.search.atoms as atoms
import factlens.search.factsearch as factsearch
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.search.news as news
import factlens.search.relate as relate
import factlens.search.semantic as semantic
import factlens.search.steps as steps
from tests.test_factsearch import Isolated

def docs():
    output=[]
    for i,text in enumerate(['市图书馆宣布周一闭馆。','The city library will close on Monday.','周一市图书馆暂停对外开放。']):
        d=steps.adapt(dict(text=text,url=f'https://example.org/{i}',language='en' if i==1 else 'zh'),'test')
        atom=atoms.validate(dict(line=1,quote=text,subject='市图书馆',action='闭馆',text=text,type='事实'),[(0,text,None)],d)
        output.append(dict(d,atoms=[atom]))
    return output

def propose(*args):
    return dict(groups=[dict(ids=[1,2],lead=1)])

class SemanticTest(Isolated):
    def test_evidence(self):
        b=relate.analyze(docs())
        old=library.save_bundle('a',b,False,0,0,0,0)
        semantic.merge(b,propose)
        self.assertEqual(len(b['facts']),2)
        sid=library.save_bundle('b',b,False,0,0,0,1)
        f=library.snapshot_facts(sid)['facts'][0]
        self.assertEqual(f['members'],2)
        self.assertEqual([i['quote'] for i in library.fact_evidence(f['id'],sid)['items']],[d['text'] for d in docs()[:2]])
        self.assertEqual(len(library.fact_evidence(f['id'],old)['items']),1)
        self.assertEqual(len(b['supports']),3)

    def test_protected_differences(self):
        for key,a,b in [('unit','人','吨'),('value','20','21'),('period','周一','周二'),('polarity','肯定','否定'),
                        ('kind','事实','撤回'),('proposition','服务20人','服务30人'),('subject','甲、乙','乙、甲')]:
            x=relate.analyze(docs())
            x['facts'][0][key]=a
            x['facts'][1][key]=b
            semantic.merge(x,propose)
            self.assertEqual(len(x['facts']),3,key)

    def test_unrelated_actions_and_speakers(self):
        a,b,c=docs()
        a['atoms'].append(dict(a['atoms'][0],action='维修',statement='图书馆将维修。'))
        x=relate.analyze([a,b,c])
        semantic.merge(x,propose)
        self.assertEqual(len(x['facts']),4)
        for i,d in enumerate((a,b,c)):d['atoms'][0].update(claim_type='观点',speaker=str(i))
        x=relate.analyze([a,b,c])
        semantic.merge(x,propose)
        self.assertEqual(len(x['facts']),4)

    def test_fail_closed(self):
        for fn in (None,lambda *_:None,lambda *_:dict(groups=[dict(ids=[1,8],lead=1)]),
                   lambda *_:dict(groups=[dict(ids=[1,2],lead=1),dict(ids=[2,3],lead=2)])):
            x=relate.analyze(docs())
            semantic.merge(x,fn)
            self.assertEqual(len(x['facts']),3)
        with self.assertRaises(jobs.Cancelled):
            semantic.merge(relate.analyze(docs()),lambda *_: (_ for _ in ()).throw(jobs.Cancelled()))

    def test_actual_pipeline_and_budget(self):
        for budget in (0,1):
            job=jobs.start_search(dict(q='公共服务',max_model_requests=budget),str(budget))
            with patch.dict(os.environ,FACTLENS_OFFLINE='0',ARK_API_KEY='mock',ARK_MODEL_ID='mock'),patch.object(news,'plan',return_value=dict(queries=['公共服务'])),patch.object(news,'discover',return_value=(docs(),{})),patch.object(news,'acquire',side_effect=lambda rows,p:(rows,0)),patch.object(atoms,'extract',return_value=dict(hits=3,misses=0,rejected=0,errors=[])),patch.object(ark,'model',side_effect=propose) as model:
                self.assertEqual(factsearch.execute(job['id']),'ok')
                view=jobs.search_view(job['id'])
                self.assertEqual(view['budget']['spent'],budget)
                self.assertEqual(model.call_count,budget)
                self.assertEqual(len(library.snapshot_facts(view['snapshot_id'])['facts']),3-budget)
