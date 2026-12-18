import json,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import factlens.queue.jobs as jobs
import factlens.research.research as research
import factlens.model.ark as ark
import factlens.research.report as report
import factlens.research.depth as depth

def doc(text='一项原始研究报告样本为100人。',**kwargs):
    return dict({'url':'https://doi.org/10.1001/A','title':'研究','text':text,'kind':'摘要'},**kwargs)

def setup():
    return dict(q='样本',notes=[],docs=[doc()],questions=[dict(question='研究涉及多少人？',need='样本',terms=['样本'])])

def paragraph(**kw):
    return dict({'body':'研究覆盖100人。','ids':['1.0'],'claim':'样本100人','type':'事实'},**kw)

class ResearchTest(unittest.TestCase):
    def test_last_page(self):
        d=doc('一组背景信息与研究结果无关。\n'*2500+'〔第 76 页〕\n核心指标的测算口径是按不变价计算。')
        got=research.pick([d],dict(question='核心指标的测算口径',need='不变价',terms=['核心指标']),60)
        self.assertIn(76,[p for _,_,p in got.values()])
    def test_doi(self):
        docs=[doc(kind='标题')]
        research.merge(docs,[doc(url='https://dx.doi.org/10.1001/a?utm_campaign=x')])
        self.assertEqual(len(docs),1)
        self.assertEqual(docs[0]['kind'],'摘要')
    def test_unseen_number_and_id(self):
        data={'paragraphs':[paragraph(body='研究覆盖300人。'),paragraph(ids=['4.1'])]}
        with patch.object(ark,'model',side_effect=[{"facts":[]},data,{'checks':[{'id':0,'decision':'保留'}]}]):
            x=research.review(research.compose(setup(),lambda s:None),lambda s:None)
        self.assertFalse(x['chapters'])
        self.assertEqual(x['review'][0]['decision'],'待核对')
        self.assertTrue(x['questions'][0]['issues'])
    def test_revise(self):
        data={'paragraphs':[paragraph(),paragraph()]}
        with patch.object(ark,'model',side_effect=[{"facts":[]},data,{'checks':[dict(id=0,decision='收窄',body='报道有100人。',claim='100人'),dict(id=1,decision='排除')]}]):
            x=research.review(research.compose(setup(),lambda s:None),lambda s:None)
        self.assertEqual(x['chapters'][0][1],[['报道有100人。',[0]]])
        self.assertEqual(len(x['rows']),1)
        self.assertEqual(x['stats']['decisions'],{'收窄':1,'排除':1})
    def test_review_failure(self):
        with patch.object(ark,'model',side_effect=[{'facts':[]},{'paragraphs':[paragraph()]},ark.Failure('超时')]):
            x=research.review(research.compose(setup(),lambda s:None),lambda s:None)
        self.assertIn('部分报告',x['edition'])
        self.assertEqual(x['review'][0]['decision'],'未复核')
    def test_jobs(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(jobs,'DB',Path(folder)/'test.db'),patch.object(jobs.threading,'Thread'):
            jobs.init()
            t=jobs.submit('研究',None)
            self.assertEqual(jobs.submit('研究',None)['state'],'busy')
            jobs.mark(t['id'],'规划研究问题与替代解释')
            jobs.mark(t['id'],'规划研究问题与替代解释')
            jobs.remember(t['id'],dict(questions=[dict(question='样本是多少？',alternatives=['口径不同'])],docs=[dict(kind='网页正文节选',readUrl='https://a')],queries=['样本 原始'],rounds=[dict(gaps=['缺少分母'])]))
            seen=jobs.get(t['id'])
            self.assertEqual([x['text'] for x in seen['trace']],['准备研究','规划研究问题与替代解释'])
            self.assertEqual(seen['brief']['questions'][0]['question'],'样本是多少？')
            self.assertEqual(seen['brief']['read'],1)
            self.assertEqual(seen['brief']['gaps'],['缺少分母'])
            jobs.init()
            self.assertEqual(jobs.get(t['id'])['state'],'interrupted')
            uid=jobs.submit('测试',None)['id']
            jobs.save(uid,{'test':True})
            self.assertTrue(jobs.get(uid)['result']['test'])
            jobs.remove(uid)
            self.assertEqual(jobs.get(uid)['state'],'missing')
    def test_nested_plan_and_rounds(self):
        plan=dict(questions=[dict(question='对象',english=['China industry prices'],need='价格'),dict(question='基期',need='时间')])
        with patch.object(ark,'model',side_effect=[plan,dict(gaps=['缺少数据'],queries=['反例'])]),patch.object(ark,'plugin',return_value=([],[])),patch.object(ark,'crossref',return_value=[]),patch.object(ark,'sogou',return_value=[]),patch.object(ark.international,'fetch',return_value=[doc(englishSearch=True)]):
            x=research.gather('测试',lambda q,n:([],[]),lambda s:None)
        self.assertEqual(len(x['rounds']),2)
        self.assertIn('China industry prices',x['queries'])
        self.assertEqual(x['rounds'][0]['gaps'],['缺少数据'])
    def test_units(self):
        self.assertTrue(research.comparison_warning('288亿元与90%量级差异显著。'))
        self.assertFalse(research.comparison_warning('1990年增速为10%，产值为300亿元。'))
    def test_worker_offline(self):
        """Exercise the entire job without network or model charges."""
        def model(prompt, inputs, *args, **kwargs):
            if prompt.startswith(research.PLAN):
                return {'questions':[{'question':'样本是多少？'},{'question':'研究样本有哪些局限？'}]}
            if prompt==research.GAP:return {'queries':[],'gaps':['资料不含年龄']}
            if prompt==report.PLAN:
                return dict(chapters=[dict(title=t,terms=['样本']) for t in inputs['fixed']])
            if prompt==depth.ATOMS:return dict(facts=[])
            if prompt==report.READER:return dict(takeaway='样本100人')
            if prompt==report.TABLES:return {}
            if prompt==report.WRITE:
                self.assertIn('1.0',inputs['evidence'])
                return {'paragraphs':[paragraph()]}
            if prompt==report.VERIFY:return {'checks':[dict(id=i,decision='保留',reason='原文可查') for i in range(2)]}
            raise AssertionError(prompt)
        with tempfile.TemporaryDirectory() as folder,patch.object(jobs,'DB',Path(folder)/'test.db'),patch.object(ark,'model',side_effect=model),patch.object(ark,'plugin',return_value=([],[])),patch.object(ark,'crossref',return_value=[]),patch.object(ark,'sogou',return_value=[]):
            jobs.init()
            jobs.query("INSERT INTO research(id,q,state) VALUES ('test','测试','running')")
            jobs.execute('test','样本',lambda q,n:([doc()],[]),['样本数量','研究局限'])
            r=jobs.get('test')
            self.assertEqual(r['state'],'done')
            self.assertEqual(len(r['result']['rounds']),1)
            self.assertEqual(r['result']['stats']['decisions'],{'保留':2})
            self.assertEqual(len(r['result']['chapters']),2)
            trace=json.loads(jobs.query('SELECT trace FROM research WHERE id=?',('test',))[0]['trace'])
            self.assertIn('规划研究问题与替代解释',[x['text'] for x in trace])
            self.assertTrue(any(x['text'].startswith('独立审稿') for x in trace))
