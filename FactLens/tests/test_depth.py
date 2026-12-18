import unittest
from unittest.mock import patch
import factlens.model.ark as ark
import factlens.research.depth as depth
import factlens.research.research as research
from tests.test_research import doc, paragraph, setup

class DepthTest(unittest.TestCase):
    def test_accounting(self):
        body='约5100亿元收入，并扣除同期农业税978亿元、财政支农支出1577亿元后，得出净额4500亿元；收入约15000亿元，扣除农业税1755亿元、财政支农支出3769亿元后，净额为12986亿元。'
        checks=depth.calculate(body)
        self.assertEqual([c['ok'] for c in checks],[False,False])
        self.assertIn('2545',checks[0]['detail'])
        self.assertIn('9476',checks[1]['detail'])

    def test_arithmetic(self):
        for text in ['100+20=120','3×5=15','从100人升至120人，增长20%','收入20万元，扣除成本5万元后净额15万元']:
            self.assertTrue(depth.calculate(text)[0]['ok'])
        for text in ['10÷0=1','100-20=70','从10元到15元，增长5%','收入20万元，扣除成本后净额15万元']:
            self.assertFalse(depth.calculate(text)[0]['ok'])
        self.assertFalse(depth.validate('约100亿元',['100万元'])[0]['ok'])

    def test_block_even_after_model_accepts(self):
        x=setup()
        body='收入20万元，扣除成本5万元后净额10万元。'
        x['docs'][0]['text']=body
        responses=[{'facts':[]},{'paragraphs':[paragraph(body=body,claim=body)]},{'checks':[dict(id=0,decision='保留')]}]
        with patch.object(ark,'model',side_effect=responses):
            research.review(research.compose(x,lambda _:None),lambda _:None)
        self.assertFalse(x['rows'])
        self.assertIn('15',x['review'][0]['reason'])

    def test_recursion(self):
        x=setup()
        x['queries']=[]
        x['docs'][0]['text']='参考文献《第一份原始研究》'
        def find(q):
            return [doc(title=q,url='https://example.com/'+q,text='参考文献《第二份原始研究》')]
        with patch.object(ark,'crossref',side_effect=find),patch.object(ark,'sogou',return_value=[]),patch.object(depth.fulltext,'links',return_value=[]):
            depth.trace(x,research.merge,research.identity,lambda _:None)
        self.assertEqual([(t['parent'],t['children']) for t in x['traces']],[(0,[1]),(1,[2])])

    def test_evidence_and_editor(self):
        x=setup()
        x['questions']*=2
        def model(prompt,inputs,*args):
            if prompt==depth.ATOMS:
                f=dict(id='1.0',claim='样本100人',quote='样本为100人',value='100',unit='人')
                return dict(facts=[f,dict(f,quote='不存在的原文'),dict(f,value='200')])
            if prompt==research.WRITE:return dict(paragraphs=[paragraph()])
            if prompt==depth.EDIT:
                return dict(intro=dict(body='研究样本为100人。',ids=[0,1]),ending=dict(body='样本有200人。',ids=[1]),changes=[dict(id=1,body='样本总计100人。',claim='样本100人')])
            return dict(checks=[dict(id=i,decision='保留') for i in range(4)])
        with patch.object(ark,'model',side_effect=model):
            research.review(research.compose(x,lambda _:None),lambda _:None)
        self.assertEqual(len(x['facts']),1)
        source=x['facts'][0]['sources'][0]
        self.assertTrue(x['docs'][0]['text'][source['offset']:].startswith(source['quote']))
        self.assertEqual(x['rows'][0]['part'],'intro')
        self.assertEqual(x['rows'][-1]['body'],'样本总计100人。')
        self.assertEqual(x['review'][-1]['decision'],'待核对')
