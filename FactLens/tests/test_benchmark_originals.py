import json
import sqlite3
import unittest
from copy import deepcopy
from unittest.mock import patch
import scripts.benchmark_originals as bench


class OriginalBenchmark(unittest.TestCase):
    def setUp(self):
        self.doc = dict(id='policy',publisher='Water Office',type='primary',date='2026-01-02',
                        upstream='Water Office',basis='Issued by operator',anchor='Gate opened',
                        url='https://example.org/view?id=2',aliases=['https://example.org/file.pdf'])
        self.event = dict(id='water',topic='water levels',documents=[self.doc],
                          window=['2026-01-01T10:00:00Z','2026-01-03T10:00:00Z'])
        self.page = dict(version_id='v',body_state='正文',text='Gate opened today',url=self.doc['url'])
        self.bundle = dict(versions=[self.page],origins={})

    def result(self):
        return bench.evaluate(self.event,self.bundle)[0]

    def test_alias_and_tracking(self):
        self.page['url'] += '&utm_campaign=a#part'
        self.assertTrue(self.result()['acquired'])
        self.page['url']='https://example.org/view?id=3'
        self.assertFalse(self.result()['acquired'])
        self.page.update(url=self.doc['aliases'][0],text='Gate\n opened')
        self.assertTrue(self.result()['acquired'])
        self.page['read_url']='https://example.org/login'
        self.assertFalse(self.result()['acquired'])

    def test_summary_reprint_and_bad_anchor(self):
        self.page['body_state']='摘要'
        self.assertFalse(self.result()['acquired'])
        self.page.update(body_state='正文',url='https://syndicated.org/file')
        self.assertFalse(self.result()['acquired'])
        self.page.update(url=self.doc['url'],text='Index only')
        self.assertFalse(self.result()['acquired'])

    def test_inventory_and_dedup(self):
        self.assertFalse(self.result()['recognized'])
        other=dict(self.page,version_id='other',url=self.doc['aliases'][0])
        self.bundle['versions'].append(other)
        other['retrieved']=dict(version='other',issuer='Water Office',start=0,quote='Gate opened')
        self.assertTrue(self.result()['recognized'])
        self.assertEqual(bench.stats(bench.evaluate(self.event,self.bundle))['acquired']['hits'],1)
        other['retrieved']['start']=1
        self.assertFalse(self.result()['recognized'])

    def test_validation(self):
        data=dict(events=[self.event])
        bench.validate(data)
        self.event['documents'].append(dict(self.doc,id='second'))
        with self.assertRaises(ValueError):bench.validate(data)
        self.event['documents'].pop()
        self.doc['date']='2026-01-03'
        with self.assertRaises(ValueError):bench.validate(data)
        self.doc['date']='2026-01-03T11:00:00+08:00'
        bench.validate(data)
        self.event['pairs']=[dict(left='policy',right='other',label='unknown',basis='unknown')]
        with self.assertRaises(ValueError):bench.validate(data)

    def test_anonymous_and_shared(self):
        row=self.result()
        counts=bench.stats([row,dict(row,id='copy'),dict(row,id='third',upstream=None)])
        self.assertEqual(counts['acquired'],dict(hits=3,upstream=1,anonymous=1,shared=1))
        self.assertEqual(bench.ratio(0,0),'无样本')

    def test_pairs(self):
        self.event.update(pairs=[dict(left='policy',right='other',label='same')])
        rows=[self.result(),dict(id='other',version='b')]
        with patch.object(bench.origincoverage,'measure',return_value={'pairs':[dict(versions=['b','v'])]}):
            self.assertTrue(bench.check_pairs(self.event,rows,self.bundle)[0]['flagged'])
            rows[1]['version']=None
            self.assertFalse(bench.check_pairs(self.event,rows,self.bundle)[0]['present'])

    def test_wrong_window_or_partial(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table searches(search_id, q, checkpoint)')
        db.execute('create table search_snapshots(search_id,snapshot_id,members)')
        plan=dict(window=dict(zip(('start','end'),self.event['window'])))
        db.execute('insert into searches values(1,?,?)',(self.event['topic'],json.dumps(dict(plan=plan))))
        db.execute("insert into search_snapshots values(1,'s','{}')")
        self.assertEqual(bench.read(db,'s',self.event),{})
        with self.assertRaises(ValueError):bench.read(db,'s',dict(self.event,window=['a','b']))
        db.execute('update search_snapshots set members=?',(json.dumps(dict(partial=True)),))
        with self.assertRaises(ValueError):bench.read(db,'s',self.event)
