"""Offline checks for review-only reruns. No paid calls leave the machine."""
import json,os,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request,urlopen

import factlens.http.app as app
import factlens.model.ark as ark
import factlens.queue.jobs as jobs
import factlens.research.report as report
import factlens.research.research as research
import factlens.queue.worker as worker
from tests.test_research import doc

QUOTE='文中测算为141·2亿元。这份材料也讨论了农产品的实际收购价格。'
ROOT=Path(__file__).resolve().parent.parent

def paragraph(index,body):
    return dict(body=body,text=body,e=[[0,QUOTE]],pages=[1],locations=['0.0'],why='测算',
                type='事实',role='支持',question=index,verdict='保留',reason='相符')

def saved_report(draft=True):
    bodies=['文中测算为141.2亿元。','另一章只复述收购价格的讨论。']
    rows=[paragraph(i,body) for i,body in enumerate(bodies)]
    sections=[];review=[];questions=[]
    for i,body in enumerate(bodies):
        para=paragraph(i,body)
        para.pop('verdict');para.pop('reason')
        sections.append(dict(index=i,title='第%d章'%(i+1),read=[0],paragraphs=[para],missing='',issues=[]))
        review.append(dict(decision='保留',reason='相符',question=i,row=i,original=body,candidate=body,e=[[0,QUOTE]]))
        questions.append(dict(title='第%d章'%(i+1),question='问题%d'%i,need='金额',terms=['测算'],missing='',
                              issues=[],read=1,chapter=i,hits=[0],errors=[],alternatives=[],query='测算',english=''))
    data=dict(q='夹具主题',docs=[doc(QUOTE,title='测算论文',kind='摘要')],questions=questions,rows=rows,
              chapters=[[q['title'],[[body,[0]]]] for q,body in zip(questions,bodies)],review=review,
              readerCheck=dict(completed=False,changes=[],issues=[]),notes=[],thread='规模如何比较？',
              formatVersion=2,stats=dict(read=1,used=1,englishRead=0,englishUsed=0,bodyUsed=0,decisions={'保留':2},chars=20))
    if draft:data['sourceDrafts']=sections
    return data

def model_for(changed):
    prompts=[]
    def model(prompt,material,*args,**kwargs):
        prompts.append((prompt,kwargs.get('web',args[1] if len(args)>1 else 0),material))
        if prompt==report.READER:
            changes=[]
            if changed:
                changes.append(dict(id=0,reason='术语难懂',body='材料记录了一项测算，口径仍需分开看。',claim='口径需分开看'))
            return dict(takeaway='测算需要核对口径',changes=changes,issues=[])
        if prompt==report.VERIFY:
            return dict(checks=[dict(id=p['id'],decision='保留',reason='相符') for p in material['paragraphs']])
        if prompt==report.TABLES:return {}
        raise AssertionError(prompt[:24])
    return prompts,model

class Isolated(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
        self.blocks=[]
        for name in ('gather','draft'):
            self.blocks.append(patch.object(research,name,side_effect=AssertionError(name)))
        for name in ('write','lookup'):
            self.blocks.append(patch.object(report,name,side_effect=AssertionError(name)))
        for name in ('plugin','sogou','crossref'):
            self.blocks.append(patch.object(ark,name,side_effect=AssertionError(name)))
        for item in self.blocks:item.start()
    def tearDown(self):
        for item in self.blocks:item.stop()
        jobs.DB=self.old
        self.tmp.cleanup()
    def seed(self,draft=True):
        data=saved_report(draft)
        uid='a'*32
        jobs.query("INSERT INTO research(id,q,created,state,stage,result) VALUES (?,?,?,?,?,?)",
                   (uid,data['q'],'2026-12-16T00:00:00+08:00','done','研究完成',json.dumps(data,ensure_ascii=False)))
        return uid,data

class FixtureTest(unittest.TestCase):
    def test_faults(self):
        cases={item['id']:item for item in json.loads((ROOT/'tests'/'fixtures'/'faults.json').read_text())['cases']}
        self.assertEqual(cases['missing-abstract']['kind'],'标题')
        self.assertFalse(cases['missing-abstract']['text'])
        units=cases['same-year-different-unit']
        self.assertEqual({row['year'] if 'year' in row else units['year'] for row in units['rows']},{units['year']})
        self.assertEqual(len({row['unit'] for row in units['rows']}),2)
        years=cases['same-unit-different-year']
        self.assertEqual({row['unit'] for row in years['rows']},{years['unit']})
        self.assertEqual(len({row['year'] for row in years['rows']}),2)
        row=dict(body=cases['unsourced-person']['body'],text=cases['unsourced-person']['body'],e=[[0,QUOTE]])
        state=dict(drafts=[dict(index=0,paragraphs=[row])])
        report.screen_stories(state)
        self.assertNotIn('张大爷',row['body'])
        pdf=cases['english-pdf']
        self.assertEqual(pdf['kind'],'PDF 文本节选')
        self.assertNotRegex(pdf['text'],'[一-鿿]')
        dot=cases['middle-dot-decimal']
        self.assertFalse(research.numeric_flags(dot['claim'],[dot['quote']]))
        self.assertIn(dot['normalized'],dot['claim'])

class AdapterTest(unittest.TestCase):
    def test_offline_and_replay_do_not_call_network(self):
        def explode(*args,**kwargs):raise AssertionError('network')
        with patch.object(ark,'transport',side_effect=explode),patch.dict(os.environ,{'FACTLENS_OFFLINE':'1'}):
            with self.assertRaises(ark.Failure) as caught:
                ark.model('提示',{'原文':True},100)
        self.assertIn('离线测试拒绝外网',str(caught.exception))
        token=ark.use(ark.Hooks(step='verify',replay={}))
        try:
            with patch.object(ark,'transport',side_effect=explode),patch.dict(os.environ,{'FACTLENS_OFFLINE':''}):
                with self.assertRaises(ark.Failure) as missed:
                    ark.model('提示',{'原文':True},100)
        finally:ark.reset(token)
        self.assertIn('步骤 verify',str(missed.exception))
    def test_ledger_omits_prompt_and_key(self):
        seen=[]
        token=ark.use(ark.Hooks(step='reader',on_reserved=seen.append,on_response=seen.append))
        payload={'output':[{'type':'message','content':[{'type':'output_text','text':'{"ok":1}'}]}],
                 'usage':{'input_tokens':3,'output_tokens':4},'id':'req_1'}
        env={'ARK_CHAT_BASE_URL':'https://ark.cn-beijing.volces.com/api/v3','ARK_API_KEY':'secret-key','ARK_MODEL_ID':'m','FACTLENS_OFFLINE':''}
        try:
            with patch.object(ark,'transport',return_value=payload),patch.dict(os.environ,env):
                self.assertEqual(ark.model('PROMPT SECRET',{'private':True},100),{'ok':1})
        finally:ark.reset(token)
        blob=json.dumps(seen,ensure_ascii=False)
        self.assertNotIn('PROMPT SECRET',blob)
        self.assertNotIn('secret-key',blob)
        self.assertNotIn('private',blob)
        self.assertEqual(seen[-1]['usage'],{'input_tokens':3,'output_tokens':4})
        self.assertEqual(seen[-1]['provider_request_id'],'req_1')
        self.assertEqual(seen[0]['step'],'reader')

class ReviewRunTest(Isolated):
    def test_rereview_reuses_unchanged_chapters(self):
        uid,data=self.seed()
        before=jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result']
        prompts,model=model_for(False)
        created=jobs.submit_review(uid,'once')
        again=jobs.submit_review(uid,'once')
        self.assertEqual(created['id'],again['id'])
        self.assertEqual(len(jobs.query('SELECT run_id FROM runs')),1)
        with patch.object(ark,'model',side_effect=model):
            self.assertEqual(worker.execute_run(created['run_id']),'ok')
        self.assertEqual(jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result'],before)
        self.assertEqual([prompt for prompt,_web,_material in prompts],[report.READER,report.TABLES])
        self.assertTrue(all(web==0 for _prompt,web,_material in prompts))
        child=jobs.get(created['id'])
        self.assertEqual(child['state'],'done')
        self.assertEqual(child['result']['reviewBasis'],'草稿')
        self.assertEqual(child['result']['revisionDiff']['kept'],2)
        self.assertFalse(jobs.query("SELECT 1 FROM events WHERE kind='search'"))
        offer=jobs.get(uid)['reviewOffer']
        self.assertEqual(offer['basis'],'草稿')
        self.assertEqual(offer['failedStep'],'全文读者审稿')
        self.assertIsNone(offer['remaining'])
        self.assertGreaterEqual(offer['retained']['paragraphs'],2)
    def test_changed_paragraph_is_checked_without_rewrite(self):
        uid,_data=self.seed()
        prompts,model=model_for(True)
        created=jobs.submit_review(uid,'edit')
        with patch.object(ark,'model',side_effect=model):
            self.assertEqual(worker.execute_run(created['run_id']),'ok')
        verified=[item for item in prompts if item[0]==report.VERIFY]
        self.assertEqual(len(verified),1)
        self.assertEqual([row['id'] for row in verified[0][2]['paragraphs']],[0])
        self.assertNotIn(report.WRITE,[item[0] for item in prompts])
    def test_manuscript_is_labeled(self):
        uid,_data=self.seed(draft=False)
        prompts,model=model_for(False)
        created=jobs.submit_review(uid,'manuscript')
        self.assertEqual(created['basis'],'成稿')
        with patch.object(ark,'model',side_effect=model):
            worker.execute_run(created['run_id'])
        notes=jobs.get(created['id'])['result']['notes']
        self.assertIn('基于成稿复审，未恢复原草稿',notes)
        self.assertNotIn('sourceDrafts',jobs.get(created['id'])['result'])
    def test_unknown_charge_is_not_resent(self):
        uid,data=self.seed()
        before=jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result']
        calls=[]
        def transport(req,timeout):
            calls.append(1)
            raise OSError('reset')
        env={'ARK_CHAT_BASE_URL':'https://ark.cn-beijing.volces.com/api/v3','ARK_API_KEY':'secret-key','ARK_MODEL_ID':'m','FACTLENS_OFFLINE':''}
        created=jobs.submit_review(uid,'drop')
        with patch.object(ark,'transport',side_effect=transport),patch.dict(os.environ,env):
            self.assertEqual(worker.execute_run(created['run_id']),'unknown')
            worker.recover()
            self.assertIn(worker.execute_run(created['run_id']),('unknown','stopped'))
        self.assertEqual(calls,[1])
        self.assertEqual(jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result'],before)
        attempt=jobs.query('SELECT status,response FROM attempts')[0]
        self.assertEqual(attempt['status'],'reserved')
        self.assertFalse(attempt['response'])
        blob=json.dumps(jobs.query('SELECT * FROM attempts'),ensure_ascii=False)
        self.assertNotIn('secret-key',blob)
        self.assertNotIn(data['rows'][0]['body'],blob)
        self.assertEqual(jobs.get(created['id'])['state'],'partial')
        self.assertIn('未自动重发',jobs.get(created['id'])['stage'])
    def test_restart_keeps_live_lease_and_requeues_unsent_step(self):
        uid='c'*32
        run_id='d'*32
        step_id='e'*32
        jobs.query("INSERT INTO research(id,q,created,state,stage) VALUES (?,?,?,?,?)",
                   (uid,'题',jobs.now(),'running','审稿'))
        jobs.query("""INSERT INTO runs(run_id,parent_run_id,legacy_id,topic,status,basis,budget_limit,budget_used,created)
                      VALUES (?,?,?,?,?,?,?,?,?)""",(run_id,None,uid,'题','running','草稿',3,0,jobs.now()))
        jobs.query("""INSERT INTO steps(step_id,run_id,chapter_id,stage,revision,status,owner,lease_until,attempt)
                      VALUES (?,?,?,?,?,?,?,?,?)""",
                   (step_id,run_id,'all','reader',1,'running','held',jobs.later(120),1))
        jobs.init()
        self.assertEqual(jobs.get(uid)['state'],'running')
        self.assertEqual(jobs.query('SELECT owner FROM steps WHERE step_id=?',(step_id,))[0]['owner'],'held')
        jobs.query("UPDATE steps SET lease_until=? WHERE step_id=?",('2000-01-01T00:00:00+08:00',step_id))
        worker.recover()
        self.assertEqual(jobs.query('SELECT status FROM steps WHERE step_id=?',(step_id,))[0]['status'],'queued')
        self.assertFalse(jobs.query('SELECT 1 FROM attempts'))
    def test_revision_route_returns_same_id(self):
        uid,_data=self.seed()
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        port=server.server_address[1]
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            def post(key):
                req=Request('http://127.0.0.1:%d/api/v2/runs/%s/revisions'%(port,uid),data=b'{}',method='POST',headers={
                    'Content-Type':'application/json','Origin':'http://127.0.0.1:%d'%port,'Idempotency-Key':key})
                with urlopen(req,timeout=5) as res:
                    self.assertEqual(res.status,202)
                    return json.load(res)
            first,second=post('route-key'),post('route-key')
            self.assertEqual(first['id'],second['id'])
            self.assertEqual(len(jobs.query('SELECT run_id FROM runs')),1)
        finally:
            server.shutdown()
            server.server_close()

if __name__=='__main__':
    unittest.main()
