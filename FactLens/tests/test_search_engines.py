import os
import unittest
from unittest.mock import patch
import factlens.queue.jobs as jobs
import factlens.search.news as news
import factlens.search.participants as participants
import factlens.search.search_engines as engines

PLAN=dict(topic='river flood',queries=['river flood'],window={},languages=['en'])
ACTOR=dict(name='Council',role='机构',query='Council river flood')
def hit(path):
    return dict(url='https://water.example.org/'+path,title='River flood report')

class EngineTest(unittest.TestCase):
    def test_html(self):
        page=b'<div id="web"><ol><li><a href="https://a.org/r"><b>River</b> &amp; flood</a></li></ol></div>'
        self.assertEqual(engines.parse('Yahoo JP',page),[dict(url='https://a.org/r',title='River & flood')])
        page=b'<h3 class="res-title "><a href="/redirect" data-mdurl="https://a.org/r">River</a></h3>'
        self.assertEqual(engines.parse('360',page),[dict(url='https://a.org/r',title='River')])
        with self.assertRaises(PermissionError):engines.parse('360',b'<title>captcha</title>')

    def test_fallback_counts_novel_only(self):
        def provider(engine,q):
            if engine=='Yahoo JP':return [hit('old?utm_source=x'),dict(title='dictionary',url='https://a.org/x')]
            if engine=='360':return [hit('new'),hit('new'),dict(title='River flood',url='https://localhost/a')]
            return [hit('last')]
        router=engines.Router(PLAN,None,5,[hit('old')],provider)
        rows=router.run([ACTOR])
        self.assertEqual([a['state'] for a in router.audit],['仅重复','候选不足','成功'])
        self.assertEqual([x['engine'] for x in rows],['360','Bing Web'])
        self.assertEqual(router.remaining,2)
        self.assertEqual(router.run([ACTOR]),[])
        self.assertEqual(router.audit[-1]['fallback'],'360 · 候选不足')

    def test_failure_isolation(self):
        def provider(engine,q):
            if engine=='Yahoo JP':raise PermissionError()
            if engine=='360':raise TimeoutError()
            return []
        router=engines.Router(PLAN,None,4,provider=provider)
        router.run([ACTOR,dict(ACTOR,query='weather')])
        self.assertEqual([a['state'] for a in router.audit],['访问受限','超时','超时','无结果'])
        self.assertEqual(router.remaining,0)
        self.assertEqual(router.run([ACTOR]),[])

    def test_site_and_reserved_budget(self):
        actor=dict(ACTOR,query='site:example.org river flood')
        router=engines.Router(PLAN,None,3,provider=lambda e,q:[hit('x'),dict(hit('y'),url='https://example.org.fake.com/x')])
        self.assertEqual(len(router.run([actor],2)),1)
        self.assertEqual(router.remaining,2)
        router.run([actor])
        self.assertTrue(router.audit[1]['fallback'])

    def test_cancel_and_offline(self):
        def stop(*args):raise jobs.Cancelled()
        with self.assertRaises(jobs.Cancelled):engines.Router(PLAN,None,2,provider=stop).run([ACTOR])
        with patch.dict(os.environ,FACTLENS_OFFLINE='1'),patch.object(engines,'urlopen') as request:
            self.assertEqual(participants.leads(dict(versions=[]),PLAN,None,7),([],[]))
            request.assert_not_called()

    def test_initial_search(self):
        with patch.dict(os.environ,FACTLENS_OFFLINE='0'),patch.object(news.channels,'gather',return_value=([],dict(requests=1))),patch.object(engines,'fetch',return_value=[hit('x'),hit('y')]) as fetch:
            docs,meta=news.discover(PLAN,dict(max_requests=2),None,None)
            self.assertEqual(meta['requests'],2)
            self.assertEqual(len(docs),2)
            self.assertTrue(all(d['body_state']=='标题' for d in docs))
            fetch.assert_called_once()

    def test_search_view_does_not_count_success_as_failure(self):
        row=dict(search_id='a',q='x',created='',state='done',stage='',result='{}',budget_limit=0,budget_used=0,parent_snapshot='')
        logs=[dict(status=status,hits=0) for status in ('成功','无相关结果','限流','超时','候选不足')]
        with patch.object(jobs,'query',side_effect=[[row],logs]),patch.object(jobs,'cost_summary',return_value={}):
            self.assertEqual(jobs.search_view('a')['channels']['failed'],2)
