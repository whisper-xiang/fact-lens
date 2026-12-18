import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import factlens.http.app as app
import factlens.model.ark as ark
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.research.studies as studies

class StudyTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,jobs,'DB',jobs.DB)
        jobs.DB=Path(tmp.name)/'test.db'
        jobs.init()
        self.uid='c'*32
        self.body='张乙对工农剪刀差进行面板研究，数据为120万元。'
        d=dict(title='统计研究',text=self.body,url='https://example.org/1',kind='正文')
        self.x=dict(docs=[d,dict(d,url='https://example.org/mirror'),dict(d,url='https://example.org/3',kind='摘要'),
                          dict(d,url='https://example.org/4',text='这是没有引用的原文。')],rows=[dict(e=[[0,self.body],[1,self.body]])])
        self.raw=json.dumps(self.x)
        jobs.query("insert into research(id,q,state,result) values (?,?,'done',?)",(self.uid,'工农剪刀差',self.raw))
        library.ingest(self.uid,self.x)

    def test_group_cache_and_exact_evidence(self):
        self.assertEqual(studies.submit(self.uid)['maximum'],1)
        studies.submit(self.uid)
        value=dict(cards=[dict(doc=1,authors=['张乙','错名'],kind='新闻报道',items=[
            dict(type='数据',text='金额120万元',refs=[1]),
            dict(type='数据',text='金额120亿元',refs=[1]),
            dict(type='数据',text='金额999万元',refs=[1]),
            dict(type='结论',text='错误编号',refs=[2])])])
        with patch.object(ark,'model',return_value=value) as model:
            self.assertTrue(studies.once())
            self.assertEqual(studies.submit(self.uid)['state'],'done')
            self.assertFalse(studies.once())
            self.assertEqual(model.call_count,1)
        result=studies.view(self.uid)
        self.assertEqual(len(result['docs']),1)
        d=result['docs'][0]
        self.assertEqual(d['aliases'],[2])
        self.assertEqual(d['card']['authors'],['张乙'])
        items=d['card']['items']
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['type'],'转引')
        self.assertEqual(items[0]['refs'][0]['text'],self.body)
        x=dict(q='工农剪刀差',docs=[])
        library.enrich(x)
        self.assertEqual(x['docs'][0]['studyOffsets'],[0])
        self.assertEqual(jobs.query('select result from research')[0]['result'],self.raw)
        jobs.query("update passages set text='已变更' where version_id=?",(d['vid'],))
        self.assertNotIn('card',studies.view(self.uid)['docs'][0])

    def test_failed_calls_do_not_repeat(self):
        studies.submit(self.uid)
        with patch.object(ark,'model',side_effect=ark.Failure('连接失败')) as model:
            studies.once()
            self.assertEqual(studies.submit(self.uid)['state'],'partial')
            studies.once()
            self.assertEqual(model.call_count,1)

    def test_links(self):
        docs=[dict(title='样本',card=dict(items=[dict(id=n+'.0',type='方法',text='同一估计')])) for n in ('1','2')]
        pair=dict(a='1.0',b='2.0',type='口径不同',text='研究对象不同')
        with patch.object(studies,'request',return_value=dict(links=[pair,dict(pair,b='1.0'),dict(pair,b='3.0'),dict(pair,a='2.0',b='1.0')])):
            self.assertEqual(studies.compare(self.uid,docs),[pair])

    def test_host_guard(self):
        path='/api/v2/studies/'+self.uid
        self.assertEqual(app.perform('GET',path,{'Host':'external.test'},b'',8765)[0],403)
        self.assertEqual(app.perform('POST',path,{'Host':'127.0.0.1:8765'},b'{}',8765)[0],403)
        self.assertEqual(app.perform('GET',path,{'Host':'127.0.0.1:8765'},b'',8765)[0],200)
