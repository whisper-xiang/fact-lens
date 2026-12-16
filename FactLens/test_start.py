"""A repeated submit reuses the research instead of starting another one."""
import json,os,tempfile,threading,time,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request,urlopen

import app,jobs


class StartTest(unittest.TestCase):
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
    def test_same_key_starts_one_research(self):
        with patch.object(jobs.threading,'Thread') as started:
            first=jobs.start('题','same',lambda *args:None)
            second=jobs.start('题','same',lambda *args:None)
            third=jobs.start('另一题','other',lambda *args:None)
            self.assertEqual(started.call_count,1)
        self.assertEqual(first['id'],second['id'])
        self.assertTrue(second['duplicate'])
        self.assertEqual(third['state'],'busy')
        self.assertEqual(len(jobs.query('SELECT id FROM research')),1)
        jobs.query("UPDATE research SET state='done',stage='研究完成' WHERE id=?",(first['id'],))
        with patch.object(jobs.threading,'Thread') as started:
            again=jobs.start('新题','same',lambda *args:None)
            self.assertEqual(started.call_count,0)
        self.assertEqual(again['id'],first['id'])
        self.assertTrue(again['duplicate'])
        self.assertEqual(len(jobs.query('SELECT id FROM research')),1)
    def test_route_rejects_a_repeat_and_a_paste(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        port=server.server_address[1]
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            def post(key,payload):
                headers={'Content-Type':'application/json','Origin':'http://127.0.0.1:%d'%port}
                if key:headers['Idempotency-Key']=key
                req=Request('http://127.0.0.1:%d/api/v2/runs'%port,data=json.dumps(payload).encode(),method='POST',headers=headers)
                try:
                    with urlopen(req,timeout=5) as res:
                        return res.status,json.load(res)
                except HTTPError as exc:
                    return exc.code,{}
            with patch.object(jobs,'execute',lambda *args:None):
                first=post('route-key',{'q':'题'})
                second=post('route-key',{'q':'题'})
                other=post('route-other',{'q':'另一题'})
                time.sleep(0.2)
            self.assertEqual(first[0],202)
            self.assertEqual(second[0],202)
            self.assertEqual(first[1]['id'],second[1]['id'])
            self.assertEqual(other, (200,{'state':'busy'}))
            self.assertEqual(post('',{'q':'题'})[0],400)
            self.assertEqual(post('paste-key',{'q':'题','paste':'原文'})[0],400)
            self.assertEqual(len(jobs.query('SELECT id FROM research')),1)
        finally:
            server.shutdown()
            server.server_close()


if __name__=='__main__':
    unittest.main()
