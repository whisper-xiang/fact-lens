import copy
import factlens.search.decomposition as decomposition
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.search.provenance as provenance
import factlens.search.relate as relate
import factlens.search.semantic as semantic
import factlens.search.steps as steps
from tests.test_factsearch import Isolated

def doc(host,text,statement='测量组记录了水位变化',prefix='',**kw):
    d=steps.adapt(dict(url='https://'+host+'/item',publisher=host,text=prefix+text,**kw),'test')
    d['atoms']=[dict(statement=statement,subject='测量组',action='记录',claim_type='事实',start=len(prefix),end=len(prefix+text),
        quote=text,role='报道',speaker='',place='',period='',metric='',scope='',value='',unit='',base='',polarity='肯定')]
    return d

def analyse(*docs):
    b=relate.analyze(docs)
    provenance.trace(b)
    return b

class TraceTest(Isolated):
    def test_distinct_domains_not_independent(self):
        a=doc('a.org','当地水位今日发生变化。')
        b=doc('b.org','今天当地的水位有所变化。')
        r=analyse(a,b)
        self.assertIsNone(r['stats']['independent'])
        self.assertEqual(r['facts'][0]['provenance']['direct'],0)
        b['via']=a['url']
        r=analyse(a,b)
        self.assertEqual(r['source_edges'][0]['kind'],'标注转载')
        self.assertEqual(r['facts'][0]['provenance']['chains'],1)
        self.assertEqual(r['source_edges'][0]['from_version'],r['versions'][0]['version_id'])

    def test_direct_vs_reprint(self):
        a=doc('a.org','我们实地测得桥下水位上升。')
        b=doc('b.org','We measured a rise in water levels at the bridge.')
        r=analyse(a,b)
        self.assertEqual(r['facts'][0]['provenance']['direct'],2)
        self.assertIsNone(r['stats']['independent'])
        r=analyse(a,dict(a,url=b['url'],publisher='b.org'))
        self.assertEqual(r['stats']['direct_publishers'],0)
        self.assertEqual(r['source_edges'][0]['kind'],'正文相同')

    def test_common_attribution_and_unknown(self):
        a=doc('a.org','据《城市日报》报道，水位上涨。')
        b=doc('b.org','《城市日报》报道水位已经上涨。')
        r=analyse(a,b,doc('c.org','匿名人士透露水位上涨。'))
        self.assertEqual(r['source_edges'][0]['kind'],'共同署源')
        self.assertEqual(r['supports'][2]['trace']['kind'],'匿名消息')
        self.assertEqual(r['stats']['direct_publishers'],0)

    def test_long_overlap(self):
        shared='山谷南部的监测站昨日确认水位持续上涨，技术人员已经开展沿岸地形复核工作，具体结果需要等待所有工作人员返回后汇总。'
        x=analyse(doc('a.org',shared),doc('b.org','本报讯，'+shared))
        self.assertEqual(x['source_edges'][0]['kind'],'疑似同稿')
        self.assertIn(x['source_edges'][0]['evidence'],shared)

    def test_parallel_clauses_preserve_parent_and_distinct_ids(self):
        line='甲馆延长开放时间，乙馆暂停开放。'
        d=doc('a.org',line,line)
        d['atoms'][0]['subject']='甲馆、乙馆'
        parts=[dict(subject=s,action=a,text=s+a,kind='事实',span=s+a) for s,a in [('甲馆','延长开放时间'),('乙馆','暂停开放')]]
        def split(*args):return dict(splits=[dict(id=1,parts=parts)])
        stats=decomposition.run([d],split)
        self.assertEqual(stats['split_added'],1)
        r=analyse(d)
        self.assertEqual(r['stats']['passages'],1)
        self.assertEqual(len(r['facts']),2)
        self.assertFalse(semantic.compatible(*r['facts']))
        sid=library.save_bundle('test',r,False,1,0,0,0)
        self.assertEqual(len(jobs.query('SELECT * FROM claims')),2)
        for f in r['facts']:
            e=library.fact_evidence(f['fact_id'],sid)['items'][0]
            self.assertEqual(e['parent'],line)
            self.assertIn(e['span'],line)
        other=copy.deepcopy(r['facts'][1])
        other['supports'][0]['claim']['version_id']='other'
        self.assertFalse(semantic.compatible(r['facts'][0],other))

    def test_reject_and_cancel(self):
        d=doc('a.org','剧院开门，书店关门。','剧院开门，书店关门。')
        original=copy.deepcopy(d)
        for call in (None,lambda *_:None,lambda *_:dict(splits=[dict(id=1,parts=[{},{}])])):
            decomposition.run([d],call)
            self.assertEqual(d,original)
        with self.assertRaises(jobs.Cancelled):
            decomposition.run([d],lambda *_: (_ for _ in ()).throw(jobs.Cancelled()))
