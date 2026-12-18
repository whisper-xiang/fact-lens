import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
import factlens.model.ark as ark
import factlens.research.comparisons as cmp
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.research.studies as studies


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,jobs,'DB',jobs.DB)
        jobs.DB=Path(tmp.name)/'db'
        jobs.init()
        self.docs=[dict(n=n,title='研究',card=dict(items=[
            dict(id=f'{n}.0',type='数据',text='转述',refs=[dict(text=f'实际收入为{n}万元。')]),
            dict(id=f'{n}.1',type='补注',text='不应发送',edited=True)])) for n in (9,12)]
        self.pool=cmp.inputs(self.docs)

    def test_source_only(self):
        self.assertEqual(list(self.pool),['9.0','12.0'])
        pair=dict(a=1,b=2,type='口径不同',left='9万元',right='12万元',text='计量对象不同。')
        links,diag=cmp.check(dict(links=[dict(pair,left='12万元'),dict(pair,right='12亿元'),pair,
            dict(pair,a=2,b=2),dict(pair,a=2,b=1,left='',right='')]),self.pool)
        self.assertEqual([(v['a'],v['b']) for v in links],[('9.0','12.0')])
        self.assertEqual(sum(diag.values()),4)
        self.assertEqual(diag['数字或单位未见于对应原文'],2)

    def test_idempotency_and_ambiguous_relation(self):
        for _ in range(2):cmp.enqueue('demo',self.docs)
        row=dict(a=1,b=2,left='最早使用',right='正式采用',type='直接分歧',text='说法相反')
        with patch.object(ark,'model',return_value=dict(links=[row])) as model:
            cmp.process('demo',self.docs)
            cmp.process('demo',self.docs)
            self.assertEqual(model.call_count,1)
        self.assertEqual(cmp.read('demo',self.pool)['results'][0]['type'],'分歧待核')
        self.assertFalse(cmp.read('demo',['9.0'])['results'])

    def test_unsupported_combinations(self):
        for phrase in ['2001—2005年利润为123万元','2001年利润为120—150万元','2001年利润为120万元至150万元',
                       '截至2001年利润为120万元','2001年利润约为120万元','2001年利润为120万元；2001年利润为30万元']:
            self.assertFalse(cmp.measurements(phrase),phrase)
        self.assertEqual(cmp.measurements('2001年利润为0·1万元。')[('利润','万元','2001年')],Decimal('0.1'))

    def test_scan_without_notes(self):
        chunks=['按工资法计算，2001年收益额为80·3万元；2002年收益额为95·2万元。[1]',
                '按工时法计算，2001年收益额为99·4万元；2002年收益额为95·5万元。[2]',
                '[1] 王甲：《估计方法》，第8页。','[2] 王甲：《估计方法》，第9页。']
        doc=dict(kind='正文',title='资料',url='https://example.org/doc',text='\n'.join(chunks))
        library.ingest('demo',dict(docs=[doc]))
        vid=jobs.query('select version_id from run_sources')[0]['version_id']
        docs=[dict(n=1,vid=vid)]
        result=cmp.scan(docs)
        self.assertEqual(len(result),1)
        self.assertTrue(result[0]['sameWork'] and result[0]['sameDocument'])
        self.assertEqual([r['delta'] for r in result[0]['values']],['0.3','19.1'])
        jobs.query("update passages set text='变更' where start=0")
        self.assertFalse(cmp.scan(docs))
