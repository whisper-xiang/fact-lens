import io,json,os,unittest
from unittest.mock import patch
import factlens.research.originals as originals
import factlens.fetch.fulltext as fulltext
import factlens.research.research as research
import factlens.research.report as report
import factlens.queue.worker as worker


class OriginalsTest(unittest.TestCase):
    def test_yearbook(self):
        html='<table><tr><th>全国各种价格总指数（1978年=100）</th></tr>'
        html+='<tr><td>年份</td><td>收购价格</td><td>工业品零售价格</td><td>综合比价指数</td></tr>'
        html+=''.join(f'<tr><td>{y}</td><td>101</td><td></td><td>102</td></tr>' for y in range(1978,1999))
        text,_=fulltext.article((html+'</table>').encode())
        self.assertEqual(len(text.splitlines()),21)
        for row in text.splitlines():
            self.assertIn('1978年=100',row)
            self.assertIn('综合比价指数',row)
            self.assertIn('101 | | 102',row)

    def test_locations(self):
        doi='10.1234/alpha'
        def load(key):
            return io.BytesIO(json.dumps(dict(doi='https://doi.org/'+key,locations=[
                dict(is_oa=True,pdf_url='https://a.edu/ok.pdf',landing_page_url='http://localhost/x'),
                dict(is_oa=False,pdf_url='https://a.edu/no.pdf')])).encode())
        with patch.object(originals.http,'urlopen',side_effect=[load(doi),load('10.1234/beta')]):
            self.assertEqual(originals.locations(doi),['https://a.edu/ok.pdf'])
            self.assertEqual(originals.locations(doi),[])

    @patch.dict(os.environ,FACTLENS_OFFLINE='0')
    def test_merge_and_checkpoint(self):
        d=dict(title='农业价格指数',text='摘要资料',kind='摘要',url='https://doi.org/10.1234/abc')
        x=dict(q='农业经济',docs=[d],questions=[dict(title='价格分析',hits=[0])])
        with patch.object(originals,'locations',return_value=['https://a.edu/test']),patch.object(fulltext,'download',
                return_value=(('<article>农业价格指数。'+'农业价格的研究方法。'*80+'</article>').encode(),'https://a.edu/test','text/html')) as get:
            for _ in range(2):originals.acquire(x,lambda s:None,lambda x:None)
            self.assertEqual(get.call_count,1)
        self.assertEqual(len(x['docs']),1)
        self.assertEqual(d['originalText'],'摘要资料')
        self.assertEqual(x['acquisition'][0]['index'],0)
        self.assertEqual(d['kind'],'网页正文节选')

    @patch.dict(os.environ,FACTLENS_OFFLINE='0')
    def test_unread_not_added(self):
        x=dict(q='工农剪刀差',docs=[],questions=[dict(title=t,need='背景',hits=[]) for t in report.HISTORY])
        with patch.object(fulltext,'download',side_effect=OSError):
            originals.acquire(x,lambda s:None,lambda x:None)
        self.assertEqual(len(x['acquisition']),5)
        self.assertTrue(all('index' not in a for a in x['acquisition']))
        self.assertFalse(x['docs'])

    def test_restart(self):
        with patch.object(worker,'acquire_slot',side_effect=[False,True]) as slot,patch.object(worker.time,'sleep'),patch.object(worker,'_stop',True):
            worker.loop('test')
            self.assertEqual(slot.call_count,2)

    def test_quoted_price_rows_only(self):
        quote='1978年=100 农产品收购 | 农村工业品 | 工农业商品 | 综合比价指数 | 1979 | 102.0 | | 101.9 | | 122.1 | 100.1 | 82.0 |'
        doc=dict(readUrl='https://www.stats.gov.cn/sj/ndsj/2001c/i0902c.htm',text=quote)
        row=dict(body='1979年比价指数',verdict='保留',e=[[0,quote]])
        result=list(originals.price_checks([row,row],[doc]))
        self.assertEqual(len(result),1)
        self.assertIn('100.1 ÷ 122.1 × 100 ≈ 82.0',result[0]['cells'][1])
        for bad in (quote.replace('82.0','84.0'),quote.replace('122.1',''),quote.replace('1978年','上年')):
            self.assertFalse(list(originals.price_checks([dict(row,e=[[0,bad]])],[dict(doc,text=bad)])))
        self.assertFalse(list(originals.price_checks([row],[dict(doc,text='')])))

