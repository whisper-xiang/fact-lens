"""An edited outline keeps each chapter id when the order changes."""
import json,os,tempfile,threading,time,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request,urlopen

import factlens.http.app as app
import factlens.queue.jobs as jobs
import factlens.research.report as report
import factlens.queue.worker as worker


A='a'*32
B='b'*32

def planned(q,fixed=None,scout=None):
    return dict(warning='',reportTitle='题名',thread='如何向读者解释？',questions=[
        dict(title='甲',question='甲？',need='查甲',query='甲',english='',terms=['甲'],alternatives=[],compare=False,**{'global':False}),
        dict(title='乙',question='乙？',need='查乙',query='乙',english='',terms=['乙'],alternatives=[],compare=False,**{'global':False}),
    ])


class OutlineTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
        self.env={name:os.environ.get(name) for name in ('ARK_API_KEY','ARK_MODEL_ID')}
        os.environ['ARK_API_KEY']='test-key'
        os.environ['ARK_MODEL_ID']='test-model'
    def tearDown(self):
        for name,value in self.env.items():
            if value is None:os.environ.pop(name,None)
            else:os.environ[name]=value
        jobs.DB=self.old
        self.tmp.cleanup()
    def test_reorder_keeps_ids(self):
        titles,ids=report.parse_chapters([dict(id=B,title='乙'),dict(id=A,title='一、甲')])
        self.assertEqual(titles,['乙','甲'])
        self.assertEqual(ids,[B,A])
        with self.assertRaises(ValueError):
            report.parse_chapters([dict(id=A,title='甲'),dict(id=A,title='乙')])
        seen=[]
        with patch.object(jobs,'execute',lambda *args:seen.append(args)):
            first=jobs.start('题','once',None,[dict(id=B,title='乙'),dict(id=A,title='甲')])
            self.assertTrue(worker.once('outline-test'))
            second=jobs.start('题','once',None,[dict(id=A,title='甲'),dict(id=B,title='乙')])
        self.assertEqual(len(seen),1)
        self.assertEqual(seen[0][3],['乙','甲'])
        self.assertEqual(seen[0][4],[B,A])
        self.assertEqual(second['id'],first['id'])
        self.assertTrue(second['duplicate'])
    def test_research_uses_the_chosen_ids(self):
        x=dict(q='题',docs=[],notes=[],queries=[],chapterIds=[A,B])
        with patch.object(report,'outline',planned),patch.object(report,'lookup',return_value=([],[],[])):
            report.investigate(x,['甲','乙'],lambda *_:None,lambda *_:None)
        self.assertEqual([t['id'] for t in x['questions']],[A,B])
        self.assertEqual([t['title'] for t in x['questions']],['甲','乙'])
        self.assertTrue(x['outlineDone'])
    def test_route_returns_the_same_chapters(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        port=server.server_address[1]
        threading.Thread(target=server.serve_forever,daemon=True).start()
        calls=[]
        def planner(q,fixed=None,scout=None):
            calls.append(q)
            return planned(q)
        try:
            def post(key,payload):
                headers={'Content-Type':'application/json','Origin':'http://127.0.0.1:%d'%port}
                if key:headers['Idempotency-Key']=key
                req=Request('http://127.0.0.1:%d/api/v2/outlines'%port,data=json.dumps(payload).encode(),method='POST',headers=headers)
                try:
                    with urlopen(req,timeout=5) as res:
                        return res.status,json.load(res)
                except HTTPError as exc:
                    return exc.code,{}
            with patch.object(report,'outline',planner):
                first=post('plan-key',{'q':'题'})
                second=post('plan-key',{'q':'题'})
            self.assertEqual(first[0],200)
            self.assertEqual(calls,['题'])
            self.assertFalse(first[1]['duplicate'])
            self.assertTrue(second[1]['duplicate'])
            self.assertEqual([c['id'] for c in first[1]['chapters']],[c['id'] for c in second[1]['chapters']])
            self.assertEqual([c['title'] for c in first[1]['chapters']],['甲','乙'])
            self.assertEqual(post('',{'q':'题'})[0],400)
            self.assertEqual(post('paste-key',{'q':'题','paste':'原文'})[0],400)
        finally:
            server.shutdown()
            server.server_close()


if __name__=='__main__':
    unittest.main()
