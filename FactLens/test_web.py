"""Progress page stays separate from the saved manuscript and the classic report."""
import json,re,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
import http.client

import app,jobs

SECRET='进度接口不应带回的正文句子。'
ROOT=Path(__file__).resolve().parent

class ProgressTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
        self.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.port=self.server.server_address[1]
    def tearDown(self):
        self.server.shutdown()
        jobs.DB=self.old
        self.tmp.cleanup()
    def get(self,path,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.port)
        conn.request('GET',path,headers=headers or {})
        res=conn.getresponse()
        body=res.read()
        conn.close()
        return res.status,dict(res.headers),body
    def seed(self):
        uid='d'*32
        saved=dict(q='进度主题',docs=[dict(title='论文',url='https://example.com/p',text=SECRET,kind='正文')],
                   rows=[dict(text='可见陈述',body='可见陈述',e=[[0,SECRET]],locations=['0.0'],type='事实')],
                   chapters=[['阅读',[['可见陈述',[0]]]]],notes=[],review=[],mode='本地规则',edition='验收')
        jobs.query("INSERT INTO research(id,q,created,state,stage,result,trace) VALUES (?,?,?,?,?,?,?)",
                   (uid,'进度主题','2026-12-16T15:00:00+08:00','done','研究完成',json.dumps(saved,ensure_ascii=False),
                    json.dumps([dict(at='2026-12-16T15:04:00+08:00',text='全文读者审稿')],ensure_ascii=False)))
        jobs.query('''INSERT INTO runs(run_id,legacy_id,topic,status,basis,budget_limit,budget_used,created)
                      VALUES (?,?,?,?,?,?,?,?)''',('e'*32,uid,'进度主题','succeeded','成稿',4,2,'2026-12-16T15:00:00+08:00'))
        jobs.query('''INSERT INTO events(run_id,seq,kind,detail,created) VALUES (?,?,?,?,?)''',
                   ('e'*32,1,'queued','仅重做审稿','2026-12-16T15:00:00+08:00'))
        jobs.query('''INSERT INTO events(run_id,seq,kind,detail,created) VALUES (?,?,?,?,?)''',
                   ('e'*32,2,'succeeded','复审完成','2026-12-16T15:04:00+08:00'))
        return uid
    def test_progress_hides_manuscript_and_keeps_steps(self):
        uid=self.seed()
        status,headers,body=self.get('/api/v2/runs/'+uid,{'Host':'127.0.0.1:%d'%self.port})
        self.assertEqual(status,200)
        data=json.loads(body)
        self.assertNotIn(SECRET,body.decode())
        self.assertNotIn('result',data)
        self.assertEqual(data['steps'][0]['text'],'全文读者审稿')
        self.assertEqual(data['budget']['remaining'],2)
        self.assertIn('openReport',data['actions'])
        self.assertIn('rereview',data['actions'])
        status,headers,body=self.get('/api/v2/runs/'+uid+'/events',{'Host':'127.0.0.1:%d'%self.port,'Last-Event-ID':'1'})
        self.assertEqual(json.loads(body)[0]['detail'],'复审完成')
        denied=self.get('/api/v2/runs/'+uid,{'Host':'evil.example'})
        self.assertEqual(denied[0],403)
    def test_classic_page_and_progress_app(self):
        status,headers,body=self.get('/')
        page=body.decode()
        self.assertIn('你想了解什么',page)
        self.assertIn('任务进度',page)
        self.assertIn('工农剪刀差',self.get('/sample')[2].decode())
        status,headers,body=self.get('/app')
        self.assertEqual(status,302)
        self.assertEqual(headers['Location'],'/app/')
        status,headers,body=self.get('/app/')
        html=body.decode()
        self.assertIn('id="root"',html)
        src=re.search(r'src="([^"]+)"',html).group(1)
        self.assertEqual(self.get(src)[0],200)
        self.assertEqual(self.get('/app/../.env')[0],404)
        missing=self.get('/app/%2e%2e/%2e%2e/.env')
        self.assertNotIn(b'ARK_API_KEY',missing[2])
