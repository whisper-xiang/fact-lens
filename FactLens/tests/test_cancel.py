"""Cancel stops later chapters and keeps the ones already finished."""
import json,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request,urlopen

import factlens.http.app as app
import factlens.fetch.fulltext as fulltext
import factlens.queue.jobs as jobs
import factlens.research.report as report
import factlens.queue.worker as worker


def chapters():
    return [dict(title='章%d'%i,query='检索',english='',hits=[],terms=[]) for i in range(1,5)]


class CancelTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
    def tearDown(self):
        jobs.DB=self.old
        self.tmp.cleanup()
    def running(self,uid,snapshot=None):
        jobs.query("INSERT INTO research(id,q,created,state,stage,trace,snapshot) VALUES (?,?,?,?,?,?,?)",
                   (uid,'取消主题',jobs.now(),'running','逐章检索','[]',json.dumps(snapshot,ensure_ascii=False) if snapshot else None))
    def test_later_chapter_is_not_dispatched(self):
        uid='a'*32
        self.running(uid)
        calls=[]
        def lookup(task):
            calls.append(task['title'])
            if len(calls)==1:jobs.cancel(uid)
            return [],[],[]
        saved=dict(q='取消主题',gatherDone=True,outlineDone=True,docs=[],notes=[],queries=[],questions=chapters())
        with patch.object(report,'lookup',side_effect=lookup),patch.object(fulltext,'expand',side_effect=AssertionError('expand')):
            with self.assertRaises(jobs.Cancelled):
                report.investigate(saved,None,lambda text:jobs.mark(uid,text),lambda item:jobs.remember(uid,item))
        self.assertEqual(set(calls),{'章1','章2','章3'})
        kept=json.loads(jobs.query('SELECT snapshot FROM research WHERE id=?',(uid,))[0]['snapshot'])
        self.assertTrue(all(item.get('searched') for item in kept['questions'][:3]))
        self.assertFalse(kept['questions'][3].get('searched'))
        self.assertEqual(jobs.get(uid)['state'],'cancelled')
        self.assertEqual(jobs.cancel(uid)['duplicate'],True)
        jobs.save(uid,dict(q='取消主题',chapters=[['不该发布',[['新句子',[]]]]]))
        self.assertEqual(jobs.get(uid)['state'],'cancelled')
        self.assertIsNone(jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result'])
        jobs.init()
        self.assertEqual(jobs.get(uid)['state'],'cancelled')
        self.assertTrue(jobs.get(uid)['resumeOffer']['gatherDone'])
    def test_queued_review_step_is_skipped(self):
        uid,run_id='b'*32,'c'*32
        self.running(uid)
        jobs.query("""INSERT INTO runs(run_id,legacy_id,topic,status,basis,budget_limit,budget_used,created)
                      VALUES (?,?,?,?,?,?,?,?)""",(run_id,uid,'取消主题','running','草稿',3,1,jobs.now()))
        jobs.query("""INSERT INTO steps(step_id,run_id,chapter_id,stage,revision,status,owner,lease_until,attempt)
                      VALUES (?,?,?,?,?,?,?,?,?)""",('d'*32,run_id,'all','reader',1,'running','held',jobs.later(120),1))
        jobs.query("""INSERT INTO steps(step_id,run_id,chapter_id,stage,revision,status,attempt)
                      VALUES (?,?,?,?,?,?,0)""",('e'*32,run_id,'all','verify',1,'queued'))
        jobs.query('''INSERT INTO attempts(step_id,attempt,request_hash,status,response) VALUES (?,?,?,?,?)''',
                   ('d'*32,1,'hash','ok','{"takeaway":"已写回"}'))
        self.assertEqual(jobs.cancel(uid)['state'],'cancelled')
        self.assertEqual(jobs.query("SELECT status FROM steps WHERE step_id=?",('d'*32,))[0]['status'],'running')
        self.assertEqual(jobs.query("SELECT status FROM steps WHERE step_id=?",('e'*32,))[0]['status'],'skipped')
        self.assertEqual(jobs.query('SELECT response FROM attempts')[0]['response'],'{"takeaway":"已写回"}')
        with patch.object(report,'read_through',side_effect=AssertionError('reader')):
            self.assertEqual(worker.execute_run(run_id),'stopped')
    def test_cancel_route_is_idempotent(self):
        uid='f'*32
        self.running(uid)
        self.assertIn('cancel',jobs.progress(uid)['actions'])
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        port=server.server_address[1]
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            def post():
                req=Request('http://127.0.0.1:%d/api/v2/runs/%s/cancel'%(port,uid),data=b'{}',method='POST',headers={
                    'Content-Type':'application/json','Origin':'http://127.0.0.1:%d'%port})
                with urlopen(req,timeout=5) as res:
                    self.assertEqual(res.status,202)
                    return json.load(res)
            first,second=post(),post()
            self.assertEqual(first['id'],second['id'])
            self.assertTrue(second['duplicate'])
            self.assertNotIn('cancel',jobs.progress(uid)['actions'])
            self.assertEqual(jobs.progress(uid)['state'],'cancelled')
        finally:
            server.shutdown()
            server.server_close()


if __name__=='__main__':
    unittest.main()
