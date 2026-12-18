import unittest
from copy import deepcopy
import factlens.search.origincoverage as coverage
import factlens.search.sourcehunt as h
from tests.test_sourcehunt import PLAN,HOST,BASE

class Traversal(unittest.TestCase):
    def test_third_hop_and_cycles(self):
        calls=[]
        base=dict(versions=[dict(url=BASE,body_state='正文',text='archived summary',version_id='a')],
                  origins=dict(matches=[dict(url=BASE,issuer='Agency',kind='当事方发布')]))
        pages={BASE:b'<a href="/press">Newsroom</a>',
               HOST+'press':b'<a href="/2026/report">River level statement</a>',
               HOST+'2026/report':b'<p>2026-01-02 River level statement. '+b'Large changes. '*20+
                    b'</p><a href="/press">Newsroom</a><a href="/file.csv">Dataset</a><a href="/file.csv#x">Dataset</a>',
               HOST+'file.csv':b'river level,reading\n'+b'2026-01-02,34\n'*24}
        def read(url):
            calls.append(url)
            return pages[url],url,'text/csv' if url.endswith('csv') else 'text/html'
        fresh,audit=h.hunt(base,PLAN,([],[]),lambda _:None,read)
        self.assertEqual(len(calls),4)
        self.assertEqual([a['depth'] for a in audit['attempts']],[1,2,3])
        self.assertEqual(audit['retrieved'][0]['path'],list(pages))
        self.assertEqual(len(fresh),2)

    def test_dated_links(self):
        raw=b'<a href="/data20260112.pdf">Data</a><a href="/data20260104.pdf">Data</a>'
        self.assertEqual([l['url'] for l in h.anchors(raw,BASE,PLAN)],[HOST+'data20260104.pdf'])

class Coverage(unittest.TestCase):
    def setUp(self):
        self.b=dict(versions=[],facts=[dict(fact_id='f',kind='事实'),dict(fact_id='o',kind='观点')],supports=[],
                    origins=dict(matches=[],acquisition=dict(attempts=[])))
        for v in ['a','b']:
            q='We measured the river level at site '+v
            self.b['versions'].append(dict(version_id=v,chain=v,text=q,body_state='正文'))
            self.b['origins']['matches'].append(dict(issuer=v,version=v,quote=q,start=0,fact='f'))
            self.b['supports'].append(dict(fact_id='f',trace=dict(direct=True),claim=dict(version_id=v,quote=q,start=0,end=len(q))))

    def test_coverage_and_direct_pair(self):
        m=coverage.measure(self.b)
        self.assertEqual((m['total'],m['covered'],len(m['pairs'])),(1,1,1))
        self.b['origins']['matches'][0]['start']=99
        self.assertFalse(coverage.measure(self.b)['pairs'])
        self.b['supports']=[]
        self.assertEqual(coverage.measure(self.b)['covered'],0)

    def test_no_false_independence(self):
        for alias in ('issuer','chain','links','edges','direct','upstream'):
            b=deepcopy(self.b)
            if alias=='issuer':b['origins']['matches'][0]['issuer']='b'
            if alias=='chain':b['versions'][0]['chain']='b'
            if alias=='links':b['supports'][0]['trace']['links']=['shared']
            if alias=='edges':b['source_edges']=[dict(from_version='a',to_version='b')]
            if alias=='upstream':b['source_edges']=[dict(from_version=v,to_version='wire') for v in ('a','b')]
            if alias=='direct':b['supports'][1]['trace']['direct']=False
            self.assertFalse(coverage.measure(b)['pairs'])

    def test_unread_anonymous_and_repeat(self):
        b=deepcopy(self.b)
        q='A source confirmed to News the announcement'
        item=dict(issuer='News',start=0,quote=q,version='c')
        b['versions'].append(dict(version_id='c',text=q,body_state='正文',retrieved=item))
        result=coverage.compare(self.b,b)
        self.assertIn('匿名',result['added'][0]['reason'])
        self.assertEqual(result['new_pairs'],0)
        self.assertEqual(result['after']['documents'],3)
        self.assertEqual(coverage.compare(b,b)['added'],[])
