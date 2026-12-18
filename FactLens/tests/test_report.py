"""Offline acceptance tests for reader-first reports. No external requests."""
import unittest
from unittest.mock import patch

import factlens.model.ark as ark
import factlens.research.depth as depth
import factlens.research.research as research
import factlens.research.report as report
from tests.test_research import doc, setup, paragraph


def candidate(body, claim=None):
    return dict(body=body,text=claim or body,e=[[0,'文中测算为141·2亿元。这份材料也讨论了农产品的实际收购价格。']])


class Checks(unittest.TestCase):
    def test_title_and_decimal(self):
        source=doc(title='1949—1978年价格研究')
        p=candidate('据《1949—1978年价格研究》，文中测算为141.2 亿元。')
        self.assertEqual(research.repair(p,[source],'保留','')[0],'保留')
        # A year in a title cannot verify an independent historical claim.
        self.assertTrue(research.audit_text('1949年收入141.2亿元。',p['e'],[source])[0])
        self.assertTrue(research.audit_text('实际收入141.2万元。',p['e'],[source])[0])
        self.assertFalse(research.numeric_flags('1,134.4%',['１１３４·４％']))

    def test_local_cut_and_reject_unsupported_conclusion(self):
        p=candidate('这份材料也讨论了农产品的实际收购价格。农民收入增加300亿元。因此已接近目标。')
        decision,reason,checks,cut=research.repair(p,[doc()],'保留','')
        self.assertEqual('收窄',decision)
        self.assertEqual(p['body'],'这份材料也讨论了农产品的实际收购价格。')
        self.assertEqual(len(cut),2)
        self.assertIn('300',reason)
        p=candidate('1977年年收入增加300亿元。')
        self.assertEqual(research.repair(p,[doc()],'保留','')[0],'待核对')

    def test_claim_does_not_erase_valid_body(self):
        p=candidate('价格差额为141.2亿元。','增长300亿元')
        self.assertEqual(research.repair(p,[doc()],'保留','')[0],'保留')
        self.assertEqual(p['text'],p['body'])

    def test_trace_ignores_profile(self):
        x=dict(q='工农剪刀差',queries=[],docs=[
            doc('《云南林业相关研究》《自然保护区与贫困》'+'无关文字。'*50+'《工农剪刀差的核算研究》')])
        with patch.object(ark,'sogou',return_value=[]),patch.object(ark,'crossref',return_value=[]):
            depth.trace(x,research.merge,research.identity,lambda _:None)
        self.assertEqual([a['label'] for a in x['traces']],['工农剪刀差的核算研究'])

    def test_bad_outline(self):
        for titles in [['一、甲','甲'],[''],['甲',' '],['甲','乙','甲'],['a'*61,'b'],'甲乙']:
            with self.assertRaises(ValueError):
                report.validate_outline(titles)

    def test_custom_and_topic(self):
        with patch.object(ark,'model',return_value={'chapters':[dict(title='策略'+str(i)) for i in range(8)]}):
            self.assertEqual(report.outline('产品')['questions'][0]['title'],'策略0')
            self.assertEqual(report.outline('工农剪刀差')['questions'][0]['title'],report.HISTORY[0])
            manual=report.outline('工农剪刀差',['基本知识','区域案例'])
            self.assertEqual([t['title'] for t in manual['questions']],['基本知识','区域案例'])

    def test_unsupported_math(self):
        x=dict(q='样本',stats={},questions=[],rows=[
            dict(why='方法',verdict='保留',body='样本100人，价格100元。',e=[[0,'样本100人，价格100元。']])])
        with patch.object(ark,'model',return_value=dict(
                values=[dict(id=0,label='样本',value='100',unit='人'),dict(id=0,label='价格',value='100',unit='元'),
                        dict(id=0,label='捏造',value='200',unit='元')],
                comparisons=[dict(left=0,right=1)],methods=[dict(id=12,name='假方法',measure='样本',limit='抽样')])):
            report.appendices(x,lambda _:None)
        self.assertEqual(len(x['appendices']['data']),2)
        self.assertFalse(x['appendices']['calculations'])
        self.assertFalse(x['appendices']['methods'])

    def test_unsourced_character(self):
        row=candidate('李大爷家的田今年又少了。原文讨论了多个省份不同农产品的实际收购价格。')
        x=dict(drafts=[dict(index=0,paragraphs=[row])])
        report.screen_stories(x)
        self.assertNotIn('李大爷',row['body'])
        self.assertTrue(x['screened'])

    def test_period_mismatch(self):
        x=dict(q='年度',stats={},questions=[],rows=[
            dict(why='价格',verdict='保留',body='2010年价格涨10%，2018年价格涨30%。',e=[[0,'10%和30%']])])
        with patch.object(ark,'model',return_value=dict(values=[
            dict(id=0,label='2010年价格',value='10',unit='%'),
            dict(id=0,label='2018年价格',value='30',unit='%')])):
            report.appendices(x,lambda _:None)
        self.assertEqual(2,len(x['appendices']['data']))
        self.assertFalse(x['appendices']['calculations'])

    def test_eight_chapters(self):
        lookup=[]
        def model(prompt,inputs,*args):
            if prompt.startswith(research.PLAN):
                return dict(questions=[dict(question='对象'),dict(question='价格')])
            if prompt==research.GAP:return {}
            if prompt==report.PLAN:
                return dict(chapters=[dict(title=t,question='金额是多少？',query='搜索'+t,terms=['金额']) for t in report.HISTORY])
            if prompt==depth.ATOMS:return dict(facts=[])
            if prompt==report.WRITE:
                return dict(paragraphs=[paragraph(body=inputs['focus']['title']+'1977年的金额分别为690.7亿元和934.8亿元。',claim='两种测算不同')],missing='期初记录')
            if prompt==report.READER:
                return dict(takeaway='两种测算不同',intro=dict(body='总额受假设影响。',ids=[0,3]),
                            changes=[dict(id=0,reason='术语难懂',body='通俗的例子说明两种测算不同。',claim='两种测算不同')])
            if prompt==report.VERIFY:
                return dict(checks=[dict(id=v['id'],decision='保留') for v in inputs['paragraphs']])
            if prompt==report.TABLES:
                return dict(values=[dict(id=4,label='1977年剪刀差差额方法甲',value='690.7',unit='亿元'),
                                    dict(id=4,label='1977年剪刀差差额方法乙',value='934.8',unit='亿元')],
                            comparisons=[dict(left=0,right=1)],methods=[dict(id=4,name='折算',measure='工农价格',limit='比例')])
            raise AssertionError()
        def plugin(q,deep):
            lookup.extend(q)
            return [],[]
        source=doc('工农剪刀差两种方法1977年的金额分别为690·7亿元和934·8亿元。')
        with patch.object(ark,'model',side_effect=model),patch.object(ark,'plugin',side_effect=plugin),patch.object(ark,'sogou',return_value=[]),patch.object(ark,'crossref',return_value=[]):
            x=report.run('工农剪刀差',lambda q,n:([source],[]),lambda _:None)
        self.assertEqual([t for t,ps in x['chapters']],report.HISTORY)
        self.assertTrue(all('搜索'+t in lookup for t in report.HISTORY))
        self.assertEqual(x['rows'][0]['part'],'intro')
        self.assertIn('通俗',x['rows'][1]['body'])
        self.assertEqual(len(x['readerCheck']['changes']),1)
        self.assertEqual(len(x['appendices']['gaps']),8)
        self.assertIn('244.1',x['appendices']['calculations'][0]['cells'][1])
        self.assertEqual(len(x['appendices']['methods']),1)
        for row in x['rows']:
            for pid,(i,t) in zip(row['locations'],row['e']):
                self.assertEqual(source['text'][int(pid.split('.')[1]):][:len(t)],t)
