import json
import ssl
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import factlens.fetch.article_extract as ae
import factlens.fetch.fulltext as fulltext
import factlens.search.sourcehunt as h
from tests.test_sourcehunt import PLAN,BASE,HOST,L

TEXT='River level observations from the hydrology department. '*10

def script(node,kind='type="application/ld+json"'):
    return ('<script '+kind+'>'+json.dumps(node)+'</script>').encode()

def page(extra=''):
    return ('<article><p>'+TEXT+'</p></article>'+extra).encode()

class Extraction(unittest.TestCase):
    def test_graph(self):
        raw=script({'@graph':[{'@type':'Person','name':'X'},{'@type':'NewsArticle','articleBody':TEXT,
            'datePublished':'2026-01-03','author':[{'name':'Alice'}],'publisher':{'name':'Journal'}}]})
        body,m=ae.extract(raw,BASE,'Loading')
        self.assertEqual(body,TEXT.strip())
        self.assertEqual((m.byline,m.site,m.date),('Alice','Journal','2026-01-03'))
        d=dict(url=BASE,title='River level observations',kind='摘要',text='',news_article=True)
        fulltext.expand(d,lambda u:(raw,u,'text/html'))
        self.assertEqual(d['article_author'],'Alice')

    def test_state(self):
        raw=script(dict(props=dict(pageProps=dict(article=dict(body=TEXT,publishedAt='2026-01-04')))),'id="__NEXT_DATA__"')
        body,m=ae.extract(raw,BASE,'')
        self.assertEqual((m.date,body),('2026-01-04',TEXT.strip()))

    def test_wrong_story_and_paywall(self):
        raw=script({'@type':'Article','url':HOST+'other','articleBody':TEXT})
        self.assertFalse(ae.extract(raw,BASE,'')[0])
        with self.assertRaises(PermissionError):
            ae.extract(script({'@type':'Article','articleBody':TEXT,'isAccessibleForFree':False}),BASE,'')
        with self.assertRaises(PermissionError):ae.extract(b'',BASE,'Captcha')

    def test_date_and_alternates(self):
        raw=b'''<meta content="2026-01-03" name="dateModified">
        <time datetime="2026-02-30" itemprop="datePublished"></time>
        <link rel="alternate" href="https://other.org/press.pdf" type="application/pdf">
        <link href="/story" rel="canonical"><link href="/story#top" rel="amphtml">
        <link href="http://127.0.0.1/test" rel="amphtml">'''
        info=ae.Article(raw,BASE)
        self.assertEqual(info.date,'')
        self.assertEqual(info.links,[(HOST+'story','规范地址')])
        self.assertEqual(ae.Article(b'<meta content="2026-01-04" name="PubDate">',BASE).date,'2026-01-04')

    def test_status(self):
        for exc,state in [(ssl.SSLCertVerificationError(),'证书校验失败'),(TimeoutError(),'连接或读取超时'),
                          (HTTPError(BASE,404,'',None,None),'地址失效 · HTTP 404'),(PermissionError(),'访问受限')]:
            self.assertEqual(ae.failure(exc),state)
        self.assertEqual(h.inspect_link(L,PLAN,{},lambda u:(b'bad',u,'application/json'))[1],'正文解析失败')

    def test_no_video_shell(self):
        self.assertFalse(ae.extract(b'<meta property="og:type" content="video.other">',BASE,'Navigation '*25)[0])

    def test_retry_and_stop(self):
        rows=[dict(url=BASE,title='river level',source='参与方补搜',actor='River',rank=0,focused=False)]
        for error,n in [(TimeoutError(),2),(PermissionError(),1),(HTTPError(BASE,429,'',None,None),1)]:
            calls=[]
            def read(u):
                calls.append(u)
                raise error
            docs,log=h.actor_pages(dict(versions=[]),PLAN,rows,read)
            self.assertEqual((len(log),len(calls)),(n,n))
            self.assertFalse(docs)

    def test_alternate(self):
        rows=[dict(url=BASE,title='river level',source='参与方补搜',actor='River',rank=0,focused=False)]
        def read(u):
            if u==BASE:return b'<link rel="amphtml" href="/story">',u,'text/html'
            return page('<time itemprop="datePublished" datetime="2026-01-03"></time>'),u,'text/html'
        docs,log=h.actor_pages(dict(versions=[]),PLAN,rows,read)
        self.assertEqual([x['status'] for x in log],['正文不足','待核正文'])
        self.assertEqual(docs[0]['discovered_from'],BASE)

    def test_pdf_layout(self):
        class Page:
            def extract_text(self,**kw):
                if not kw:raise ValueError()
                return TEXT
        with patch('pypdf.PdfReader') as reader:
            reader.return_value.pages=[Page()]
            self.assertIn('River level',fulltext.read_pdf(b'pdf')[0])
