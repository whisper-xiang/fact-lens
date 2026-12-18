"""Continue an interrupted research without repeating finished chapters."""
import json,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request,urlopen

import factlens.http.app as app
import factlens.model.ark as ark
import factlens.fetch.fulltext as fulltext
import factlens.queue.jobs as jobs
import factlens.research.report as report
import factlens.research.research as research


def snapshot():
    doc=dict(url='https://example.com/a',title='已读材料',text='正文里有已完成的章节。',kind='网页正文节选',
             attempted=True,readUrl='https://example.com/a')
    questions=[
        dict(title='已检索章',question='已经查过的问题',query='已检索',english='',hits=[0],searched=True,terms=['已检索']),
        dict(title='未检索章',question='还没查的问题',query='未检索',english='',hits=[],terms=[]),
    ]
    drafts=[dict(index=0,title='已检索章',drafted=True,facts=[],read=[],issues=[],missing='',
                 paragraphs=[dict(body='已写章节保持不变。',text='已写章节保持不变。',e=[])])]
    return dict(q='断点主题',gatherDone=True,outlineDone=True,docs=[doc],questions=questions,drafts=drafts,queries=[],notes=[])


class ResumeTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
    def tearDown(self):
        jobs.DB=self.old
        self.tmp.cleanup()
    def test_offer_only_when_progress_can_be_kept(self):
        self.assertIsNone(report.resume_offer(dict(q='题',questions=[dict(title='章')],drafts=[])))
        self.assertTrue(report.resume_offer(dict(q='题',questions=[dict(title='旧章',searched=True)],drafts=[]))['repeatGather'])
        done=dict(questions=[dict(title='甲'),dict(title='乙')],drafts=[dict(index=0,drafted=True),dict(index=1,drafted=True)])
        self.assertIsNone(report.resume_offer(done))
        self.assertIsNone(report.resume_offer(dict(chapters=[['章',[]]],questions=[dict(searched=True)],drafts=[])))
        with self.assertRaises(ValueError):
            report.continue_research(dict(q='题'),lambda *args:(_ for _ in ()).throw(AssertionError('search')))
    def test_finished_chapters_are_not_searched_or_rewritten(self):
        looked,drafted=[],[]
        def lookup(task):
            looked.append(task['title'])
            return [],[],[]
        def draft(x,i,prompt=None):
            drafted.append(i)
            return dict(index=i,title='未检索章',facts=[],read=[],issues=[],missing='',
                        paragraphs=[dict(body='新章节。',text='新章节。',e=[])])
        def read_through(x,notify):
            x['readerCheck']=dict(completed=True,changes=[],issues=[])
        def verify(x,notify):
            x['rows']=[dict(text='已写章节保持不变。',e=[])]
            x['chapters']=[['已检索章',[['已写章节保持不变。',[]]]]]
        def appendices(x,notify):
            x['appendices']=dict(data=[],calculations=[],methods=[],timeline=[],gaps=[])
        saved=snapshot()
        with patch.object(report,'lookup',side_effect=lookup),patch.object(research,'draft',side_effect=draft),patch.object(research,'gather',side_effect=AssertionError('gather')),patch.object(fulltext,'expand',side_effect=AssertionError('expand')),patch.object(ark,'plugin',side_effect=AssertionError('plugin')),patch.object(ark,'sogou',side_effect=AssertionError('sogou')),patch.object(report,'read_through',read_through),patch.object(report,'verify',verify),patch.object(report,'appendices',appendices):
            done=report.continue_research(saved,lambda *args:(_ for _ in ()).throw(AssertionError('search')))
        self.assertEqual(looked,['未检索章'])
        self.assertEqual(drafted,[1])
        self.assertEqual(done['drafts'][0]['paragraphs'][0]['body'],'已写章节保持不变。')
        self.assertTrue(done['questions'][0]['searched'])
        self.assertTrue(done['questions'][1]['searched'])
        self.assertTrue(done['searchDone'])
    def test_same_key_starts_once_and_restart_does_not_resume(self):
        uid='b'*32
        saved=snapshot()
        jobs.query("INSERT INTO research(id,q,created,state,stage,snapshot) VALUES (?,?,?,?,?,?)",
                   (uid,saved['q'],jobs.now(),'interrupted','服务已重启，未自动重发请求',json.dumps(saved,ensure_ascii=False)))
        seen=jobs.get(uid)
        self.assertEqual(seen['resumeOffer']['searched'],1)
        self.assertNotIn('reviewOffer',seen)
        first=jobs.resume(uid,'same-key',lambda *args:(_ for _ in ()).throw(AssertionError('search')))
        second=jobs.resume(uid,'same-key',lambda *args:(_ for _ in ()).throw(AssertionError('search')))
        third=jobs.resume(uid,'other-key',lambda *args:(_ for _ in ()).throw(AssertionError('search')))
        self.assertEqual(len(jobs.query("SELECT id FROM dispatch WHERE kind='resume'")),1)
        self.assertEqual(first['id'],second['id'])
        self.assertTrue(second['duplicate'])
        self.assertEqual(third['state'],'busy')
        jobs.init()
        self.assertEqual(jobs.get(uid)['state'],'interrupted')
        kept=json.loads(jobs.query('SELECT snapshot FROM research WHERE id=?',(uid,))[0]['snapshot'])
        self.assertTrue(kept['questions'][0]['searched'])
        self.assertEqual(kept['drafts'][0]['paragraphs'][0]['body'],'已写章节保持不变。')
    def test_resume_route_returns_same_id(self):
        uid='c'*32
        saved=snapshot()
        jobs.query("INSERT INTO research(id,q,created,state,stage,snapshot) VALUES (?,?,?,?,?,?)",
                   (uid,saved['q'],jobs.now(),'error','研究中断，未自动重试',json.dumps(saved,ensure_ascii=False)))
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        port=server.server_address[1]
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        gate=threading.Event()
        def pause(saved,search,notify,checkpoint):
            gate.wait(5)
            done=dict(saved)
            done.update(rows=[dict(text='续写完成。',e=[])],chapters=[['章',[['续写完成。',[]]]]],appendices=dict(gaps=[]))
            return done
        try:
            def post(key):
                req=Request('http://127.0.0.1:%d/api/v2/runs/%s/resume'%(port,uid),data=b'{}',method='POST',headers={
                    'Content-Type':'application/json','Origin':'http://127.0.0.1:%d'%port,'Idempotency-Key':key})
                with urlopen(req,timeout=5) as res:
                    self.assertEqual(res.status,202)
                    return json.load(res)
            with patch.object(report,'continue_research',pause):
                first,second=post('resume-key'),post('resume-key')
                self.assertEqual(first['id'],second['id'])
                self.assertEqual(jobs.query("SELECT state FROM research WHERE id=?",(uid,))[0]['state'],'running')
                gate.set()
        finally:
            gate.set()
            server.shutdown()
            server.server_close()


if __name__=='__main__':
    unittest.main()
