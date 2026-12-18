import gzip
import unittest
from unittest.mock import patch

import factlens.search.originalreview as originalreview
import factlens.search.origincoverage as origincoverage
import factlens.search.participants as participants
import factlens.search.public_news as public_news
import factlens.search.sourcehunt as sourcehunt
import factlens.search.steps as steps

PLAN=dict(topic='river flood',queries=['river flood'],window=dict(start='2025-01-01',end='2025-01-31'))
URL='https://riverjournal.example.org/news'

def page(text, url='https://riverjournal.org/news'):
    text+=' River flood levels rose.'*15
    return dict(url=url,text=text,title='River flood',published='2025-01-10',body_state='正文',
                version_id=steps.version_id(url,text))

class ReviewTest(unittest.TestCase):
    def test_direct_only(self):
        doc=page('Two inspectors told River Journal that levels rose.')
        self.assertEqual(originalreview.direct(doc,{})['issuer'],'River Journal')
        for other in [dict(doc,via=URL),dict(doc,url=URL),dict(doc,text='Republished from an agency. '+doc['text'])]:
            self.assertIsNone(originalreview.direct(other,{}))

    def test_audit_and_immutable(self):
        doc=page('They told River Journal this morning.')
        base=dict(versions=[doc,dict(doc,published='2024-10-20',url=URL,version_id='old')])
        reviewed=sourcehunt.reviewed(base,base,PLAN)
        self.assertNotIn('retrieved',doc)
        self.assertEqual(len(origincoverage.inventory(reviewed)),1)
        self.assertEqual(reviewed['origins']['coverage']['added'],[])
        self.assertEqual(origincoverage.measure(reviewed)['pairs'],[])
        self.assertEqual(sourcehunt.reviewed(reviewed,reviewed,PLAN),reviewed)

    def test_dates(self):
        self.assertEqual(sourcehunt.visible_date('Published 12th January 2025'),'2025-01-12')
        self.assertEqual(sourcehunt.visible_date('Published 35 January 2025'),'')
        self.assertEqual(sourcehunt.visible_date('发布时间：2025-01-09 17:00'),'2025-01-09')

    def test_official(self):
        doc=page('We approved additional funds.', 'https://river.gov/decision')
        doc['title']='River official statement'
        self.assertIsNotNone(originalreview.direct(doc,{}))
        self.assertIsNone(originalreview.direct(dict(doc,url='https://river.gov.example.org/'),{}))

    def test_budget_and_unsafe_hits(self):
        bundle=dict(versions=[page('According to the River Safety Council, there is a risk.')])
        calls=[]
        def provider(query):
            calls.append(query)
            return [dict(url=url,title='river flood') for url in ['http://127.0.0.1/a',URL,URL]]
        actors,rows=participants.leads(bundle,PLAN,None,1,provider)
        self.assertEqual(len(calls),1)
        self.assertIn('River Safety Council',calls[0])
        self.assertEqual(len(rows),2)
        self.assertEqual(len(participants.shortlist(rows,PLAN,[])),1)
        self.assertEqual(participants.leads(bundle,PLAN,None,0,provider),([],[]))
        self.assertEqual(len(calls),1)

    def test_retry_over_unverified_mirror(self):
        url='https://river.gov/release'
        doc=page('A river authority approved flood gates.',url)
        doc.update(title='River official statement')
        doc['retrieved']=originalreview.direct(doc,{})
        mirror=page('A river authority approved flood gates.')
        base=dict(versions=[mirror,dict(url=url,title='River flood official statement',body_state='标题')])
        with patch.object(sourcehunt,'inspect_link',return_value=(doc,'机构原件候选')):
            docs,log=sourcehunt.actor_pages(base,PLAN,[])
            self.assertEqual(docs,[doc])
            self.assertEqual(log[0]['kind'],'首轮地址重读')
            base['versions'].append(doc)
            self.assertEqual(sourcehunt.actor_pages(base,PLAN,[]),([],[]))

    def test_compressed_content_limit(self):
        data=gzip.compress(b'a'*200)
        self.assertEqual(public_news.unpack(data,200),b'a'*200)
        with self.assertRaises(ValueError):public_news.unpack(data,199)

    def test_trace_with_unavailable_model(self):
        doc=page('The river spokesperson told River Journal the results.')
        base=dict(versions=[doc],stats={},facts=[],supports=[])
        audit=dict(pages=0,channels=[],rooms=[],attempts=[],retrieved=[])
        with patch.object(sourcehunt.jobs,'query',return_value=[dict(n=1)]), \
             patch.object(sourcehunt,'overseas',return_value=([],[])), \
             patch.object(sourcehunt,'hunt',return_value=([],audit)), \
             patch.object(participants,'search',return_value=[]):
            result=sourcehunt.enhance(base,PLAN,{},'test',None,lambda _:None,None,[],dict(model_blocked=True))
        self.assertEqual(len(origincoverage.inventory(result)),1)
        self.assertEqual(result['origins']['matches'],[])
        self.assertEqual(result['supports'],[])
        self.assertEqual(result['origins']['coverage']['after']['covered'],0)

    def test_prefer_located_release(self):
        doc=page('A river authority issued a statement.', 'https://river.gov/statement')
        doc['title']='River official statement'
        extra=[dict(doc)]
        doc['retrieved']=originalreview.direct(doc,{})
        audit=dict(retrieved=[])
        sourcehunt.merge_actor_pages(extra,audit,[doc,doc],[],[])
        self.assertEqual(extra,[doc])
        self.assertEqual(len(audit['retrieved']),1)
