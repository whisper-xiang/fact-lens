"""Progress page stays separate from the saved manuscript and the classic report."""
import json,re,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
import http.client

import factlens.http.app as app
import factlens.queue.jobs as jobs

SECRET='进度接口不应带回的正文句子。'
ROOT=Path(__file__).resolve().parent.parent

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
        self.assertIn('id="root"',body.decode())
        page=self.get('/legacy')[2].decode()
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
    def test_report_returns_cited_quote_only(self):
        parent,child='a'*32,'b'*32
        unused='这句未被引用，不该出现在阅读接口。'
        quote='可见的引文。'
        old=dict(q='阅读主题',docs=[dict(title='论文',url='https://example.com/p',text=unused+quote,kind='正文')],
                 rows=[dict(body='旧句子。',text='旧句子。',e=[])],chapters=[['旧章',[['旧句子。',[]]]]],notes=[])
        saved=dict(q='阅读主题',docs=[dict(title='论文',url='javascript:alert(1)',text=unused+quote,kind='正文')],
                   rows=[dict(body='可见陈述',text='可见陈述',e=[[0,quote]])],
                   chapters=[['阅读',[['可见陈述',[0]]]]],notes=[],
                   readerCheck=dict(completed=True,issues=['口径仍需分开看']),
                   appendices=dict(gaps=[dict(cells=['阅读','缺同年对照'])]))
        for uid,data,state_parent in ((parent,old,None),(child,saved,parent)):
            jobs.query("INSERT INTO research(id,q,created,state,stage,result,parent) VALUES (?,?,?,?,?,?,?)",
                       (uid,'阅读主题','2026-12-16T15:00:00+08:00','done','研究完成',json.dumps(data,ensure_ascii=False),state_parent))
        status,headers,body=self.get('/api/v2/reports/'+child,{'Host':'127.0.0.1:%d'%self.port})
        self.assertEqual(status,200)
        text=body.decode()
        self.assertNotIn(unused,text)
        self.assertNotIn('javascript:',text)
        data=json.loads(text)
        self.assertEqual(data['chapters'][0]['paragraphs'][0]['text'],'可见陈述')
        self.assertEqual(data['chapters'][0]['paragraphs'][0]['evidence'][0]['quote'],quote)
        self.assertEqual(data['sources'][0]['url'],'')
        self.assertEqual(data['gaps'],['阅读　缺同年对照'])
        self.assertEqual(data['compare']['kept'],0)
        self.assertIn('旧句子。',data['compare']['removed'])
        self.assertEqual(self.get('/api/v2/reports/'+child,{'Host':'evil.example'})[0],403)
        self.assertEqual(self.get('/api/v2/reports/not-an-id')[0],404)
        missing=json.loads(self.get('/api/v2/reports/'+'c'*32,{'Host':'127.0.0.1:%d'%self.port})[2])
        self.assertEqual(missing['state'],'missing')
