import unittest
from unittest.mock import patch
import factlens.search.sourcehunt as h
import factlens.search.steps as steps

PLAN=dict(terms=['river level'],queries=['river level'],topic='river level',window={'start':'2026-01-01','end':'2026-01-10'})
HOST='https://agency.example.org/'
BASE=HOST+'bulletin'
L=dict(parent=BASE,url=HOST+'results.pdf',label='Measurements',kind='附件')

class AcquisitionTest(unittest.TestCase):
    def test_links(self):
        links=list(h.anchors(b'<a href="/file.pdf">PDF</a><a href="https://127.0.0.1/x.pdf">PDF</a><script><a href="/false.pdf">PDF</a></script><a href="/press">Newsroom</a>',BASE,PLAN))
        self.assertEqual([d['url'] for d in links],[HOST+'file.pdf',HOST+'press'])
    def test_duplicates(self):
        text='Observed daily water levels from the monitoring stations\nBy Test Contributor\n'
        self.assertTrue(h.duplicate(text+'a'*500,'https://one.example.com/news',[dict(url=BASE,text=text+'b'*500)]))
        self.assertFalse(h.duplicate('a'*5000,HOST+'long_report.pdf',[dict(url=HOST+'long_report.htm',text='b'*250)]))
    def test_table(self):
        raw=('river level,reading\n'+'2026-01-02,34\n'*20).encode()
        data,status=h.inspect_link(dict(L,url=HOST+'table.csv'),PLAN,{'agency.example.org':'Agency'},lambda u:(raw,u,'text/csv'))
        self.assertEqual(status,'发布方附件')
        self.assertIn(' | ',data['text'])
        data,status=h.inspect_link(L,PLAN,{},lambda u:(raw.replace(b'2026',b'2020'),u,'text/csv'))
        self.assertIsNone(data)
    def test_pdf_redirect_and_date(self):
        with patch.object(h.fulltext,'read_pdf',return_value=('January 5, 2026 River level monitoring. '*12,1)):
            for url,category in [(L['url'],'发布方附件'),('https://elsewhere.org/file.pdf','待核正文')]:
                data,state=h.inspect_link(L,PLAN,{'agency.example.org':'Agency'},lambda u:(b'%PDF-1',url,'application/pdf'))
                self.assertEqual(state,category)
    def test_no_model(self):
        page=steps.adapt(dict(url=BASE,text='existing article text'),'test')
        page['version_id']='old'
        base=dict(versions=[page],stats={},origins=dict(matches=[dict(kind='当事方发布',url=BASE,issuer='Agency',version='old',fact='f')]))
        def read(u):
            if u==BASE:return b'<a href="results.csv">Data</a>',u,'text/html'
            return b'river level,reading\n'+b'2026-01-02,34\n'*20,u,'text/csv'
        fresh,audit=h.hunt(base,PLAN,([],[]),lambda _:None,read)
        out=h.archive(base,dict(base,origins={}),fresh,audit)
        self.assertEqual(len(out['versions']),2)
        self.assertEqual(len(base['versions']),1)
        self.assertEqual(len(out['origins']['matches']),1)
        self.assertFalse(out['versions'][-1]['reading']['complete'])
    def test_newsroom(self):
        links=list(h.anchors(b'<a href="/reports/2026/level">River level forecast</a>',BASE,PLAN,room=True))
        self.assertEqual(links[0]['kind'],'发布中心条目')
    def test_media_attribution(self):
        l=dict(L,label='River Gazette',kind='正文引用')
        raw=b'<meta property="og:site_name" content="River Gazette"><meta property="article:published_time" content="2026-01-03"><article><p>River level rose, sources told The Gazette. '+b'Further context. '*16+b'</p></article>'
        for label,expected in [('River Gazette','媒体自采线索'),('another outlet','待核正文')]:
            _,status=h.inspect_link(dict(l,label=label),PLAN,{},lambda u:(raw,u,'text/html'))
            self.assertEqual(status,expected)
