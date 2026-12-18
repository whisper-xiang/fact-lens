"""Offline checks for fact search, replay rules, and the deep-research baseline."""
import json,os,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request,urlopen

import factlens.http.app as app
import factlens.model.ark as ark
import scripts.baseline as baseline
import factlens.search.channels as channels
import factlens.research.depth as depth
import factlens.search.factsearch as factsearch
import factlens.flags as flags
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.research.originals as originals
import factlens.research.prewrite as prewrite
import factlens.search.relate as relate
import factlens.research.report as report
import factlens.research.research as research
import factlens.search.steps as steps
import factlens.queue.worker as worker

WIRE='甲港港务局通告：当地时间2026-06-01 14时起，小型客船可以复航，货船仍受限制。'

def material(**extra):
    row=dict(title='材料',url='https://example.test/item',text='甲港小型客船可以复航。',language='zh',published='2026-06-01T14:00:00+08:00',
             publisher='示例社',region='甲国',region_basis='出版地登记',role='媒体',place='甲港')
    row.update(extra)
    return row

def wire_set():
    origin=material(url='https://example.test/wire',title='原稿',publisher='甲港通讯社',role='通讯社',text=WIRE)
    rows=[origin]
    for index in range(5):
        rows.append(material(url=f'https://example.test/copy{index}',title='转载',publisher=f'转载媒体{index}',via=origin['url'],text=WIRE))
    rows.append(material(url='https://example.test/en1',title='译稿',publisher='海外英文报',language='en',via=origin['url'],text=WIRE+'译自通讯社原稿。'))
    rows.append(material(url='https://example.test/en2',title='译稿二',publisher='另一译报',language='en',via=origin['url'],text='Translated. '+WIRE))
    return rows


def baseline_sample():
    return json.loads((Path(__file__).parent/'fixtures'/'dr_baseline.json').read_text())


def seed_corrected_report():
    """A published report whose first citation was corrected in a newer document version."""
    uid='d'*32
    old='通告写明数量为18艘。'
    new='通告写明数量为16艘。'
    stable='小型客船可以复航。'
    saved=dict(q='甲港恢复通航了吗',reportTitle='甲港通航范围',formatVersion=1,
               docs=[dict(title='通告',url='https://example.test/notice',text=old,libraryVersion='ver-old',kind='正文'),
                     dict(title='范围',url='https://example.test/scope',text=stable,libraryVersion='ver-stable',kind='正文')],
               rows=[dict(question=0,body='当时依据18艘。',text='当时依据18艘。',verdict='保留',e=[[0,'18艘']]),
                     dict(question=0,body='范围仍是小型客船可以复航。',text='范围仍是小型客船可以复航。',verdict='保留',e=[[1,stable]])],
               chapters=[['结论',[['当时依据18艘。',[0]],['范围仍是小型客船可以复航。',[1]]]]],
               questions=[dict(title='结论',searched=True)],readerCheck=dict(completed=True,issues=[]))
    jobs.query('INSERT INTO research(id,q,created,state,stage,result) VALUES (?,?,?,?,?,?)',
               (uid,saved['q'],'2026-12-17T00:00:00+08:00','done','完成',json.dumps(saved,ensure_ascii=False)))
    library.writeback_report(uid,saved)
    jobs.query('INSERT INTO documents(doc_id,canonical_key,title) VALUES (?,?,?)',('doc-notice','example.test/notice','通告'))
    jobs.query('''INSERT INTO document_versions(version_id,doc_id,content_hash,text,kind,source_url,fetched_at)
                  VALUES (?,?,?,?,?,?,?)''',('ver-old','doc-notice','h-old',old,'正文','https://example.test/notice','2026-12-17T00:00:00+08:00'))
    jobs.query('''INSERT INTO document_versions(version_id,doc_id,content_hash,text,kind,source_url,fetched_at)
                  VALUES (?,?,?,?,?,?,?)''',('ver-new','doc-notice','h-new',new,'正文','https://example.test/notice','2026-12-17T02:00:00+08:00'))
    jobs.query('INSERT INTO documents(doc_id,canonical_key,title) VALUES (?,?,?)',('doc-scope','example.test/scope','范围'))
    jobs.query('''INSERT INTO document_versions(version_id,doc_id,content_hash,text,kind,source_url,fetched_at)
                  VALUES (?,?,?,?,?,?,?)''',('ver-stable','doc-scope','h-stable',stable,'正文','https://example.test/scope','2026-12-17T00:00:00+08:00'))
    return uid


def install_baseline():
    """Load the desensitized eight-chapter, resume, repair and review samples."""
    sample=baseline_sample()
    previous,eight=sample['previous'],sample['eight']
    jobs.query('INSERT INTO research(id,q,created,state,stage,result) VALUES (?,?,?,?,?,?)',
               (previous['id'],previous['result']['q'],'2026-12-17T00:00:00+08:00','done','完成',json.dumps(previous['result'],ensure_ascii=False)))
    jobs.query('INSERT INTO research(id,q,created,state,stage,result,parent) VALUES (?,?,?,?,?,?,?)',
               (eight['id'],eight['result']['q'],'2026-12-17T01:00:00+08:00','done','完成',json.dumps(eight['result'],ensure_ascii=False),previous['id']))
    jobs.query('INSERT INTO research(id,q,created,state,stage,snapshot) VALUES (?,?,?,?,?,?)',
               (sample['resume']['id'],sample['resume']['snapshot']['q'],'2026-12-17T02:00:00+08:00','running','撰写中',json.dumps(sample['resume']['snapshot'],ensure_ascii=False)))
    for key,state in (('repair','partial'),('review','partial')):
        item=sample[key]
        jobs.query('INSERT INTO research(id,q,created,state,stage,result) VALUES (?,?,?,?,?,?)',
                   (item['id'],item['result']['q'],'2026-12-17T03:00:00+08:00',state,'待处理',json.dumps(item['result'],ensure_ascii=False)))
    return sample


class Isolated(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
        self.env={name:os.environ.get(name) for name in ('FACTLENS_FACT_SEARCH','FACTLENS_FROM_SEARCH','FACTLENS_WRITEBACK','FACTLENS_CATALOG','FACTLENS_OFFLINE','ARK_API_KEY','ARK_MODEL_ID')}
    def tearDown(self):
        for name,value in self.env.items():
            if value is None:os.environ.pop(name,None)
            else:os.environ[name]=value
        jobs.DB=self.old
        self.tmp.cleanup()


class BaselineTest(Isolated):
    def test_backup_matches_history_and_pause_blocks_dispatch(self):
        jobs.query("INSERT INTO research(id,q,created,state,stage) VALUES ('abc','题','t','done','完成')")
        jobs.query("INSERT INTO citations(run_id,display_no,passage_id,start,end,quote_hash) VALUES ('abc',1,'p',0,2,'h')")
        jobs.start_search(dict(q='暂停',materials=[material()]),'pause-key')
        saved=baseline.backup(Path(self.tmp.name)/'copy')
        self.assertEqual(saved['research'],1)
        self.assertEqual(saved['citations'],1)
        self.assertFalse(jobs.paused())
        self.assertEqual(baseline.counts(saved['path'])['integrity'],'ok')
        jobs.set_paused(True)
        self.assertIsNone(worker.claim_dispatch('owner'))
        jobs.set_paused(False)
        claimed=worker.claim_dispatch('owner')
        self.assertEqual(claimed['kind'],'fact_search')

    def test_flags_default_off_and_old_start_still_works(self):
        self.assertFalse(any(flags.public().values()))
        os.environ['ARK_API_KEY']='test-key'
        os.environ['ARK_MODEL_ID']='test-model'
        started=jobs.start('空库直接研究','direct',lambda *args:None)
        self.assertEqual(started['state'],'running')
        self.assertEqual(jobs.query('SELECT COUNT(*) AS n FROM canonical_facts')[0]['n'],0)

    def test_deep_research_baseline_shapes(self):
        saved=dict(gatherDone=True,questions=[dict(question='测量是什么？')],drafts=[])
        offer=report.resume_offer(saved)
        self.assertTrue(offer['repeatGather'] is False)
        self.assertEqual(offer['searched'],0)
        questions=[dict(title=title,searched=True,chapter=None,missing='缺') for title in report.HISTORY]
        repair=dict(formatVersion=1,docs=[dict(text='x')],rows=[dict(question=0,body='已有段落',verdict='保留')],questions=questions)
        self.assertNotIn(report.HISTORY[0],report.repair_budget(repair)['titles'])
        self.assertIn(report.HISTORY[1],report.repair_budget(repair)['titles'])
        review=dict(rows=[dict(body='正文',e=[[0,'引文']],verdict='未复核')],docs=[dict(title='资料')],chapters=[['章',[]]])
        self.assertEqual(report.review_budget(review)['retained']['paragraphs'],1)
        sample=(Path(__file__).resolve().parent.parent/'docs'/'样稿'/'工农剪刀差.md').read_text()
        self.assertGreaterEqual(sample.count('\n#'),8)
        export=(Path(__file__).resolve().parent.parent/'web'/'src'/'export.ts').read_text()
        self.assertIn('附录 A',export)
        self.assertIn('附录 B',export)
        self.assertIn('附录 C',export)
        css=(Path(__file__).resolve().parent.parent/'web'/'src'/'styles.css').read_text()
        self.assertIn('.drawer',css)
        self.assertIn('max-width: 760px',css)
        self.assertFalse(depth.validate('样本为100人。',[ '样本为100人。' ]))

    def test_saved_baseline_covers_deep_research(self):
        sample=install_baseline()
        eight=jobs.report_view(sample['eight']['id'])
        self.assertEqual([chapter['title'] for chapter in eight['chapters']],report.HISTORY)
        self.assertTrue(eight['intro'])
        self.assertEqual(eight['parent'],sample['previous']['id'])
        self.assertTrue(eight['sources'])
        self.assertEqual(eight['sources'][0]['kind'],'正文')
        self.assertIn('摘要',{item['kind'] for item in eight['sources']})
        self.assertEqual(eight['sources'][0]['quote'],'公开通告写明小型客船可以复航。')
        self.assertEqual(set(eight['appendices']),{'data','calculations','methods','gaps'})
        self.assertTrue(all(claim['verdict']=='保留' for claim in eight['claims']))
        self.assertEqual(jobs.report_view(sample['previous']['id'])['state'],'done')
        offer=report.resume_offer(sample['resume']['snapshot'])
        self.assertFalse(offer['repeatGather'])
        self.assertEqual(offer['drafted'],2)
        self.assertEqual(offer['chapters'],8)
        stopped=jobs.cancel(sample['resume']['id'])
        self.assertEqual(stopped['state'],'cancelled')
        kept=jobs.query('SELECT snapshot FROM research WHERE id=?',(sample['resume']['id'],))[0]['snapshot']
        self.assertEqual(json.loads(kept)['questions'][0]['title'],report.HISTORY[0])
        resumed=jobs.resume(sample['resume']['id'],'b02-resume',lambda *_args,**_kwargs:(_ for _ in ()).throw(AssertionError('不应检索')))
        self.assertEqual(resumed['state'],'running')
        self.assertEqual(jobs.query('SELECT kind FROM dispatch WHERE id=?',(sample['resume']['id'],))[0]['kind'],'resume')
        seen={}
        def fake_continue(saved,search,notify,checkpoint):
            seen['gatherDone']=saved.get('gatherDone')
            seen['drafted']=sum(bool(item.get('drafted')) for item in saved.get('drafts') or [])
            return dict(q=saved.get('q'),rows=[],docs=[],questions=saved.get('questions') or [])
        with patch.object(report,'continue_research',side_effect=fake_continue),patch.object(research,'gather',side_effect=AssertionError('不应检索')):
            jobs._resume(sample['resume']['id'],lambda *_args,**_kwargs:(_ for _ in ()).throw(AssertionError('不应检索')))
        self.assertTrue(seen['gatherDone'])
        self.assertEqual(seen['drafted'],2)
        repair=report.repair_budget(sample['repair']['result'])
        self.assertEqual(repair['titles'],[report.HISTORY[7]])
        prepared=report.prepare_repair(sample['repair']['result'])
        self.assertEqual(prepared['repairIndices'],[7])
        self.assertTrue(prepared['drafts'][0]['paragraphs'])
        self.assertEqual(prepared['drafts'][7]['paragraphs'],[])
        budget=report.review_budget(sample['review']['result'])
        self.assertEqual(budget['retained']['chapters'],8)
        self.assertEqual(budget['failedStep'],'全文读者审稿')
        with patch.object(research,'gather',side_effect=AssertionError('不应检索')),patch.object(ark,'model',side_effect=AssertionError('不应调用模型')):
            reviewed=report.prepare_review(sample['review']['result'])
        self.assertEqual(reviewed['reviewBasis'],'成稿')
        self.assertNotIn('rows',reviewed)


class SearchTest(Isolated):
    def test_search_does_not_write_a_report_and_replays(self):
        os.environ['FACTLENS_FACT_SEARCH']='1'
        body=dict(q='甲港复航了吗',materials=wire_set(),max_model_requests=1,languages=['zh','en'])
        with patch.object(report,'run') as run,patch.object(report,'outline') as outline,patch.object(report,'write') as write,patch.object(ark,'model') as model:
            first=jobs.start_search(body,'same')
            self.assertEqual(factsearch.execute(first['id']),'ok')
            again=jobs.start_search(body,'same')
            with self.assertRaises(jobs.Conflict):jobs.start_search(dict(body,q='另一个问题'),'same')
        self.assertTrue(again['duplicate'])
        self.assertEqual(again['id'],first['id'])
        run.assert_not_called();outline.assert_not_called();write.assert_not_called();model.assert_not_called()
        other=jobs.start_search(body,'other')
        self.assertEqual(factsearch.execute(other['id']),'ok')
        snaps=jobs.query('SELECT members FROM search_snapshots WHERE search_id=? ORDER BY created',(other['search_id'] if 'search_id' in other else other['id'],))
        last=json.loads(snaps[-1]['members'])
        first_members=json.loads(jobs.query('SELECT members FROM search_snapshots WHERE search_id=? ORDER BY created DESC LIMIT 1',(first['id'],))[0]['members'])
        self.assertEqual({item['fact_id'] for item in last['facts']},{item['fact_id'] for item in first_members['facts']})
        self.assertEqual(last['model_calls'],0)
        self.assertEqual(last['extract_misses'],0)
        self.assertGreater(last['cache_hits'],0)
        support=jobs.query('SELECT COUNT(*) AS n FROM fact_support')[0]['n']
        self.assertEqual(factsearch.execute(other['id']),'stopped')
        self.assertEqual(jobs.query('SELECT COUNT(*) AS n FROM fact_support')[0]['n'],support)
        self.assertNotIn('run_id',{row['name'] for row in jobs.query('PRAGMA table_info(canonical_facts)')})

    def test_closed_supplement_does_not_search(self):
        saved=dict(q='为何不同',docs=[dict(title='通告',url='https://example.test/n',text='数量为18艘。',kind='正文')],
                   questions=[dict(question='为何不同',title='数量',need='核对',terms=[],alternatives=[])],
                   gatherDone=True,allowSupplement=False,notes=[],rows=[])
        def model(prompt,material,limit=8000,web=0,think=False):
            self.assertFalse(web)
            return dict(title='数量',thread='两组数字为何不同？',chapters=[dict(title='章',question='问',need='核对',query='数量') for _ in range(8)])
        with patch.object(ark,'model',side_effect=model),patch.object(ark,'plugin',side_effect=AssertionError('不应联网')),patch.object(ark,'sogou',side_effect=AssertionError('不应搜索')),patch.object(report.international,'fetch',side_effect=AssertionError('不应检索')):
            report.investigate(saved,None,lambda *_args:None,lambda *_args:None)
        self.assertTrue(saved['searchDone'])
        self.assertTrue(all(item.get('searched') and item.get('errors')==['已关闭补检'] for item in saved['questions']))

    def test_model_use_stays_on_the_task(self):
        os.environ['FACTLENS_FACT_SEARCH']='1'
        started=jobs.start_search(dict(q='甲港',materials=wire_set(),max_model_requests=2),'cost-search')
        factsearch.spend(started['id'])
        self.assertEqual(factsearch.execute(started['id']),'ok')
        view=jobs.search_view(started['id'])
        self.assertEqual(view['budget']['spent'],1)
        self.assertEqual(view['cost']['requests'],0)
        members=json.loads(jobs.query('SELECT members FROM search_snapshots WHERE search_id=? ORDER BY created DESC LIMIT 1',(started['id'],))[0]['members'])
        self.assertEqual(members['model_calls'],1)
        created=jobs.start('费用', 'cost-run', lambda *_args, **_kwargs: ([], []))
        payload={'output':[{'type':'message','content':[{'type':'output_text','text':'{"ok":1}'}]}],
                 'usage':{'input_tokens':3,'output_tokens':4},'id':'req_cost'}
        env={'ARK_CHAT_BASE_URL':'https://ark.cn-beijing.volces.com/api/v3','ARK_API_KEY':'secret-key','ARK_MODEL_ID':'m','FACTLENS_OFFLINE':''}
        def once(*_args, **_kwargs):
            return ark.model('PROMPT SECRET', {'private': True}, 100)
        with patch.object(report,'run',side_effect=once),patch.object(ark,'transport',return_value=payload),patch.dict(os.environ,env):
            jobs.execute(created['id'],'费用',lambda *_args, **_kwargs: ([], []))
        blob=json.dumps(jobs.query('SELECT step,status,usage FROM charges WHERE task_id=?',(created['id'],)),ensure_ascii=False)
        self.assertNotIn('PROMPT SECRET',blob)
        self.assertNotIn('secret-key',blob)
        self.assertNotIn('private',blob)
        cost=jobs.progress(created['id'])['cost']
        self.assertEqual((cost['requests'],cost['failed'],cost['input_tokens'],cost['output_tokens']),(1,0,3,4))
        self.assertGreaterEqual(cost['elapsed_ms'],0)

    def test_cancel_resume_budget_and_backfill(self):
        body=dict(q='甲港',materials=wire_set(),max_model_requests=1)
        started=jobs.start_search(body,'cancel-me')
        jobs.cancel_search(started['id'])
        self.assertEqual(factsearch.execute(started['id']),'stopped')
        jobs.resume_search(started['id'],'resume-me')
        self.assertEqual(factsearch.execute(started['id']),'ok')
        self.assertEqual(jobs.search_view(started['id'])['state'],'done')
        factsearch.spend(started['id'])
        with self.assertRaises(RuntimeError):factsearch.spend(started['id'])
        version=steps.version_id('https://example.test/old','原文中的100人。')
        jobs.query('''INSERT INTO documents(doc_id,canonical_key,title) VALUES ('d','k','旧')''')
        jobs.query('''INSERT INTO document_versions(version_id,doc_id,content_hash,text,kind,parser,text_layer,source_url,fetched_at,access_state)
                      VALUES (?,?,?,?,?,?,?,?,?,?)''',(version,'d','h','原文中的100人。','正文','p','原文','https://example.test/old','t','正文'))
        jobs.query('''INSERT INTO passages(passage_id,version_id,page,start,end,text_hash,text) VALUES ('p',?,NULL,0,8,'th','原文中的100人。')''',(version,))
        for run_id in ('run-a','run-b'):
            jobs.query('''INSERT INTO facts(fact_id,run_id,claim,subject,period,metric,value,unit,method,author,origin,status)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',(run_id+'-fact',run_id,'样本为100人','样本','','人数','100','人','','','原作','ok'))
            jobs.query("INSERT INTO evidence(fact_id,passage_id,relation) VALUES (?,'p','支持')",(run_id+'-fact',))
        jobs.query('''INSERT INTO facts(fact_id,run_id,claim,subject,period,metric,value,unit,method,author,origin,status)
                      VALUES ('orphan','run-c','没有出处','','','','','','','','','待核')''')
        library.backfill_legacy()
        library.backfill_legacy()
        self.assertEqual(jobs.query('SELECT COUNT(*) AS n FROM canonical_facts')[0]['n'],jobs.query('SELECT COUNT(DISTINCT fact_id) AS n FROM canonical_facts')[0]['n'])
        self.assertEqual(jobs.query("SELECT COUNT(*) AS n FROM canonical_facts WHERE proposition='样本为100人'")[0]['n'],1)
        self.assertGreater(jobs.query("SELECT COUNT(*) AS n FROM fact_revision_candidates WHERE status='待复核'")[0]['n'],0)

    def test_channels_time_catalog_and_failures(self):
        prompt=ark.event_queries('甲港',dict(start='2026-06-01T00:00:00+08:00',end='2026-06-02T00:00:00+08:00',timezone='+08:00'))
        self.assertIn('完整时间',prompt['prompt'])
        kept=steps.adapt(dict(title='只有标题',publish_time='2026-06-01 14:30:00+08:00'),'GDELT')
        self.assertEqual(kept['published'],'2026-06-01 14:30:00+08:00')
        self.assertEqual(steps.parse_time('2026-06-01')['tz'],None)
        self.assertEqual(steps.parse_time('2026-06-01')['precision'],'day')
        class Response:
            status=200
            def read(self):return json.dumps(dict(articles=[dict(title='Headline only',url='https://news.example/a',seendate='20260601143000',language='English',sourcecountry='US',domain='news.example')])).encode()
            def __enter__(self):return self
            def __exit__(self,*args):return False
        found,status=channels.gdelt('port',lambda *args,**kwargs:Response())
        self.assertEqual(status,'ok')
        self.assertEqual(found[0]['title'],'Headline only')
        feed='''<rss><channel><item><title>公告</title><link>https://agency.example/a</link><pubDate>Mon, 01 Jun 2026 14:00:00 +0800</pubDate><description>甲港临时管制。</description></item></channel></rss>'''
        self.assertEqual(channels.parse_feed(feed,'机构')[0]['published'],'Mon, 01 Jun 2026 14:00:00 +0800')
        os.environ['FACTLENS_OFFLINE']='1'
        records,meta=channels.gather(steps.plan(dict(q='甲港',languages=['zh'])),dict(max_requests=1),'')
        self.assertIn('离线',records[0]['error'])
        self.assertTrue(any('不能据此判断没有境外报道' in item for item in relate.analyze(records)['failures']))
        self.assertEqual(meta['requests'],1)
        os.environ.pop('FACTLENS_OFFLINE',None)
        os.environ['FACTLENS_CATALOG']='off'
        bundle=dict(q='工农剪刀差',docs=[],questions=[dict(title=title,need='背景',hits=[]) for title in report.HISTORY])
        originals.acquire(bundle,lambda *_:None,lambda *_:None)
        self.assertNotIn('acquisition',bundle)
        located=steps.locate('甲港复航。后续未读。','甲港复航。')
        self.assertEqual(steps.unread('甲港复航。后续未读。',[located]),[(len('甲港复航。'),len('甲港复航。后续未读。'))])
        self.assertNotEqual(steps.cache_key('v1'),steps.cache_key('v1','other-config'))
        self._rate_limit_uses_configured_feeds()

    def _rate_limit_uses_configured_feeds(self):
        os.environ['FACTLENS_FEEDS']=json.dumps([
            dict(name='国际报',url='https://news.example/rss',role='国际',language='en',region='英国',region_basis='出版地'),
            dict(name='一手',url='https://wire.example/rss',role='一手',language='en',region='美国',region_basis='通讯社登记'),
            dict(name='一手二',url='https://wire.example/rss2',role='一手',language='en',region='美国',region_basis='通讯社登记'),
            dict(name='一手三',url='https://wire.example/rss3',role='一手',language='en',region='美国',region_basis='通讯社登记'),
            dict(name='一手四',url='https://wire.example/rss4',role='一手',language='en',region='美国',region_basis='通讯社登记'),
            dict(name='当地港务',url='https://port.example/rss',role='事发地',language='zh',region='甲国',region_basis='机构所在地'),
        ])
        class Denied(Exception):
            code=429
        def opener(*_args,**_kwargs):raise Denied()
        def loader(url):
            title='当地公告' if 'port' in url else 'World desk'
            return f'<rss><channel><item><title>{title}</title><link>{url}/a</link><description>公开报道正文足够长。</description></item></channel></rss>'
        try:
            records,meta=channels.gather(steps.plan(dict(q='甲港',languages=['zh','en'])),dict(max_requests=12),'n02',opener,loader)
        finally:
            os.environ.pop('FACTLENS_FEEDS',None)
        self.assertTrue(any(item['error']=='限流' for item in records))
        self.assertTrue(any('不能据此判断没有境外报道' in item for item in relate.analyze(records)['failures']))
        logs=jobs.query('SELECT channel,region,role,language,status,hits FROM channel_log WHERE search_id=? ORDER BY log_id',('n02',))
        self.assertEqual(logs[0]['status'],'限流')
        self.assertEqual(logs[0]['hits'],0)
        self.assertEqual([row['region'] for row in logs if row['channel']=='RSS'],['国际','一手','一手','一手','一手','事发地'])
        self.assertEqual(meta['quotas']['国际'],2)
        self.assertEqual(meta['quotas']['一手'],0)
        self.assertEqual(meta['quotas']['事发地'],3)
        self.assertTrue(any(item['publisher']=='当地港务' and item['body_state']=='摘要' for item in records))

    def test_replay_table(self):
        chain=relate.analyze(wire_set(),dict(q='甲港',incident_region='甲国'))
        event_facts=[item for item in chain['facts'] if item['kind']=='事实']
        self.assertEqual(len(event_facts),1)
        self.assertEqual(chain['stats']['documents'],8)
        self.assertEqual(len({item['chain'] for item in chain['versions']}),1)
        joint=relate.analyze([
            material(url='https://example.test/jia',publisher='甲报',region='甲国',text='甲报报道。港务局声明：允许小型客船通行。'),
            material(url='https://example.test/yi',publisher='乙报',region='乙国',text='乙报报道。港务局声明：允许小型客船通行。'),
        ])
        self.assertEqual(joint['stats']['publishers'],2)
        self.assertEqual(joint['stats']['statements'],1)
        self.assertEqual(joint['stats']['independent'],1)
        regions=relate.analyze([
            material(publisher='星洲报',region='新加坡',region_basis='出版登记',language='zh',url='https://example.test/sg',text='新加坡华文报：甲港小型客船可以复航。'),
            material(publisher='境内英文报',region='中国大陆',region_basis='出版许可',language='en',url='https://example.test/en',text='The English desk says 甲港小型客船可以复航。'),
            material(publisher='不明媒体',region='美国',region_basis='',language='en',url='https://example.test/unknown',text='不明来源称甲港小型客船可以复航。'),
        ],dict(q='甲港',incident_region='甲国',regions=dict(abroad='中国大陆')))
        self.assertEqual(regions['stats']['foreign'],1)
        self.assertGreaterEqual(regions['stats']['unknown_region'],1)
        self.assertIn('zh',regions['stats']['languages'])
        self.assertIn('en',regions['stats']['languages'])
        ports=relate.analyze([
            material(url='https://example.test/a-stop',text='2026-06-01，甲港停航。',published='2026-06-01',place='甲港'),
            material(url='https://example.test/b-stop',text='2026-06-01，乙港停航。',published='2026-06-01',place='乙港',publisher='乙港媒体'),
            material(url='https://example.test/a-part',text='2026-06-02，甲港部分复航。',published='2026-06-02',place='甲港',publisher='甲港后续'),
        ])
        actions={(item['place'],item['action']) for item in ports['facts']}
        self.assertIn(('甲港','停航'),actions)
        self.assertIn(('乙港','停航'),actions)
        self.assertIn(('甲港','部分复航'),actions)
        self.assertNotIn(('乙港','部分复航'),actions)
        self.assertNotIn(('甲港','全面复航'),actions)
        self.assertTrue(any(edge['kind']=='状态变化' for edge in ports['fact_edges']))
        fixed=relate.analyze([
            material(url='https://example.test/notice',text='通告：共18艘客船。',published='2026-06-01T09:00:00+08:00'),
            material(url='https://example.test/notice',text='勘误：将18艘改为16艘。',published='2026-06-01T10:00:00+08:00',publisher='港务局'),
        ])
        self.assertEqual(len({item['version_id'] for item in fixed['versions']}),2)
        self.assertEqual({item['url'] for item in fixed['versions']},{'https://example.test/notice'})
        self.assertEqual(sorted(item['value'] for item in fixed['facts'] if item['value']),['16','18'])
        self.assertTrue(any(edge['kind']=='纠正' for edge in fixed['fact_edges']))
        roles=relate.analyze([
            material(text='港务局通告：甲港小型客船可以复航。',publisher='港务局',role='当事方'),
            material(url='https://example.test/see',text='目击者称甲港看到客船离港。',publisher='现场记录',role='现场'),
            material(url='https://example.test/view',text='分析师预计甲港运价上涨。',publisher='评论',role='分析'),
        ],dict(q='甲港复航',expect_roles=['受影响方']))
        self.assertTrue(any(item['kind']=='观点' for item in roles['facts']))
        self.assertTrue(any('受影响方' in gap or '货主' in gap for gap in roles['gaps']))
        numbers=relate.analyze([
            material(url='https://example.test/base-old',text='1978年=100，价格指数为80亿元。'),
            material(url='https://example.test/base-new',text='上年=100，价格指数为80亿元。',publisher='另一口径'),
            material(url='https://example.test/n18',text='2026-06-01 14时，数量为18艘。',published='2026-06-01T14:00:00+08:00',publisher='甲'),
            material(url='https://example.test/n16',text='2026-06-01 14时，数量为16艘。',published='2026-06-01T14:00:00+08:00',publisher='乙'),
        ])
        self.assertTrue(any(edge['kind']=='口径差异' for edge in numbers['fact_edges']))
        self.assertTrue(any(edge['kind']=='冲突' for edge in numbers['fact_edges']))
        self.assertEqual(sum(item['value']=='80' for item in numbers['facts']),2)
        failed=relate.analyze([
            material(text='甲港小型客船可以复航。'),
            material(url='https://example.test/gone',title='已删除',error='网页已删除',text='',publisher='旧站'),
            dict(channel='GDELT',error='超时',title='',text=''),
        ])
        self.assertTrue(failed['failures'])
        self.assertFalse(any(edge['kind']=='撤回' for edge in failed['fact_edges']))
        self.assertTrue(any('不能据此判断没有境外报道' in item or '不作为撤回' in item for item in failed['failures']))
        base=relate.analyze(wire_set(),dict(q='甲港'))
        base['created']='2026-06-02T00:00:00+08:00'
        same=relate.analyze(wire_set(),dict(q='甲港'))
        same['created']='2026-06-02T02:00:00+08:00'
        quiet=relate.changes(base,same)
        self.assertEqual(quiet['added_facts'],[])
        self.assertEqual(quiet['added_evidence'],[])
        extra=wire_set()+[material(url='https://example.test/seen',text='独立记者记录。'+WIRE,publisher='独立记者',role='现场',via='')]
        added=relate.analyze(extra,dict(q='甲港'))
        delta=relate.changes(same,added)
        self.assertEqual(delta['added_facts'],[])
        self.assertTrue(delta['added_evidence'])
        late=relate.analyze(wire_set()+[material(url='https://example.test/late',text='2020-01-01，甲港曾短暂停航。',published='2020-01-01T00:00:00+08:00',publisher='旧报')],dict(q='甲港'))
        history=relate.changes(dict(base,created='2026-06-02T00:00:00+08:00'),late)
        self.assertEqual(history['added_facts'],[])
        self.assertFalse(history['retractions'])
        shifted=relate.changes(base,dict(added,scope_hash='different'))
        self.assertFalse(shifted['comparable'])
        edge=chain['source_edges'][0]
        revised=relate.revise_edge(chain,edge['edge_id'],'独立观察')
        self.assertEqual(revised['judgment'],'人工')
        self.assertEqual(relate.revise_edge(chain,edge['edge_id'],'独立观察')['judgment'],'自动')

    def test_routes_selection_writeback_and_rollback(self):
        os.environ['FACTLENS_FACT_SEARCH']='1'
        os.environ['FACTLENS_FROM_SEARCH']='1'
        os.environ['FACTLENS_WRITEBACK']='1'
        os.environ['ARK_API_KEY']='test-key'
        os.environ['ARK_MODEL_ID']='test-model'
        body=dict(q='甲港',materials=[
            material(text='2026-06-01 14时，数量为18艘。'),
            material(url='https://example.test/other',text='2026-06-01 14时，数量为16艘。',publisher='另一家'),
        ])
        started=jobs.start_search(body,'route-search')
        self.assertEqual(factsearch.execute(started['id']),'ok')
        view=jobs.search_view(started['id'])
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        port=server.server_address[1]
        threading.Thread(target=server.serve_forever,daemon=True).start()
        def call(method,path,payload=None,key='k'):
            headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'}
            if key:headers['Idempotency-Key']=key
            req=Request(f'http://127.0.0.1:{port}'+path,data=None if payload is None else json.dumps(payload).encode(),method=method,headers=headers)
            try:
                with urlopen(req,timeout=5) as res:return res.status,json.load(res)
            except HTTPError as exc:
                raw=exc.read()
                try:body=json.loads(raw or b'{}')
                except Exception:body={}
                return exc.code,body
        try:
            self.assertEqual(call('GET','/api/v2/searches/'+started['id'],key='')[0],200)
            facts=call('GET','/api/v2/snapshots/'+view['snapshot_id']+'/facts',key='')[1]
            self.assertTrue(facts['facts'])
            conflict=next(edge for edge in facts['edges'] if edge['kind']=='冲突')
            chosen=library.selection_problem(view['snapshot_id'],[],[],[conflict['edge_id']])
            self.assertEqual(chosen[0],200)
            self.assertEqual(set(chosen[1]['fact_ids']),{conflict['from_fact'],conflict['to_fact']})
            self.assertEqual(call('POST','/api/v2/research/from-snapshot',dict(snapshot_id=view['snapshot_id'],relation_ids=[conflict['edge_id']],question='为何不同',allow_supplement=False,max_model_requests=0),key='budget')[1]['state'],'budget')
            created=call('POST','/api/v2/research/from-snapshot',dict(snapshot_id=view['snapshot_id'],relation_ids=[conflict['edge_id']],question='为何不同',allow_supplement=False,max_model_requests=2),key='from-1')
            self.assertEqual(created[0],202)
            uid=created[1]['id']
            stored=jobs.query('SELECT selection FROM research_inputs WHERE run_id=?',(uid,))
            self.assertEqual(len(stored),1)
            jobs.query("UPDATE research SET state='error' WHERE id=?",(uid,))
            jobs.query('DELETE FROM dispatch WHERE id=?',(uid,))
            resumed=jobs.resume(uid,'resume-input',lambda *_args,**_kwargs:(_ for _ in ()).throw(AssertionError('不应检索')))
            self.assertEqual(resumed['state'],'running')
            self.assertEqual(jobs.query('SELECT kind FROM dispatch WHERE id=?',(uid,))[0]['kind'],'from_snapshot')
            captured={}
            def fake_run(q,search,*_args,**kwargs):
                captured['docs']=kwargs.get('materials',{}).get('docs')
                captured['allow']=kwargs.get('allow_supplement')
                return dict(q=q,rows=[],docs=captured['docs'] or [],questions=[])
            with patch.object(report,'run',side_effect=fake_run):
                self.assertEqual(jobs.execute_from_snapshot(uid),'ok')
            self.assertFalse(captured['allow'])
            self.assertTrue(captured['docs'])
            self.assertEqual(jobs.query('SELECT selection FROM research_inputs WHERE run_id=?',(uid,))[0]['selection'],stored[0]['selection'])
            duplicate=call('POST','/api/v2/research/from-snapshot',dict(snapshot_id=view['snapshot_id'],relation_ids=[conflict['edge_id']],question='为何不同',allow_supplement=False,max_model_requests=2),key='from-1')
            self.assertTrue(duplicate[1]['duplicate'])
            conflicted=call('POST','/api/v2/research/from-snapshot',dict(snapshot_id=view['snapshot_id'],relation_ids=[conflict['edge_id']],question='另一个问题',allow_supplement=False,max_model_requests=2),key='from-1')
            self.assertEqual(conflicted[0],409)
            missing=call('POST','/api/v2/research/from-snapshot',dict(snapshot_id='a'*32,fact_ids=[facts['facts'][0]['id']],max_model_requests=2),key='missing')
            self.assertEqual(missing[0],404)
            outside=call('POST','/api/v2/research/from-snapshot',dict(snapshot_id=view['snapshot_id'],fact_ids=['b'*32],max_model_requests=2),key='outside')
            self.assertEqual(outside[0],422)
            os.environ['FACTLENS_FACT_SEARCH']=''
            os.environ['FACTLENS_FROM_SEARCH']=''
            self.assertEqual(call('POST','/api/v2/searches',dict(q='关闭'),key='off')[0],404)
            self.assertEqual(jobs.query('SELECT COUNT(*) AS n FROM searches')[0]['n'],1)
            os.environ['FACTLENS_FACT_SEARCH']='1'
            self.assertEqual(call('GET','/api/v2/searches/'+started['id'],key='')[0],200)
        finally:
            server.shutdown();server.server_close()
        saved=dict(q='题',docs=[dict(text='原文中的100人。',url='https://example.test/src',libraryVersion='ver')],
                   rows=[dict(body='原文中的100人。',text='原文中的100人。',e=[[0,'100人']]),dict(body='报告自己的句子，原文没有。',text='报告自己的句子，原文没有。')])
        first=library.writeback_report('report-1',saved)
        second=library.writeback_report('report-1',saved)
        self.assertEqual(jobs.query("SELECT COUNT(*) AS n FROM report_fact_links")[0]['n'],1)
        self.assertEqual(first['linked'],second['linked'])
        self.assertTrue(second['retry'] or second['failed'])
        self.assertEqual(jobs.query('SELECT COUNT(*) AS n FROM documents')[0]['n'],jobs.query('SELECT COUNT(*) AS n FROM documents')[0]['n'])
        before=jobs.query('SELECT COUNT(*) AS n FROM documents')[0]['n']
        library.writeback_report('report-1',saved)
        self.assertEqual(jobs.query('SELECT COUNT(*) AS n FROM documents')[0]['n'],before)
        x=dict(allowSupplement=False,docs=[],questions=[],prewrite=dict(searches=[dict(chapter=0,query='补检词',engine='搜狗')],notes=[]),preFacts={})
        with patch.object(prewrite.international,'fetch',side_effect=AssertionError('不应检索')),patch.object(prewrite.ark,'sogou',side_effect=AssertionError('不应检索')):
            prewrite.prepare(x,[],lambda *_:None,lambda *_:None)
        self.assertEqual(x['prewrite']['searches'][0]['status'],'已关闭补检')
        y=dict(allowSupplement=True,docs=[dict(title='已有',url='https://example.test/y',text='甲港复航的公开记录。',kind='正文')],questions=[dict(question='甲港',title='甲港',need='',terms=['甲港'],query='甲港')],
               prewrite=dict(searches=[dict(chapter=0,query='甲港 复航',engine='搜狗')],notes=[]),preFacts={})
        with patch.object(prewrite,'supplement',return_value=1) as supplement:
            prewrite.prepare(y,[],lambda *_:None,lambda *_:None)
        self.assertEqual(supplement.call_count,1)
        self.assertEqual(y['supplements'][0]['reason'],'甲港 复航')
        checks=steps.check_numbers('样本为100人。',['样本为100人。'])
        self.assertEqual(checks['missing'],[])

    def test_corrected_source_reviews_one_paragraph(self):
        uid=seed_corrected_report()
        before=jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result']
        links=jobs.query('SELECT paragraph,claim_id,version_id FROM report_fact_links WHERE report_id=? ORDER BY paragraph',(uid,))
        view=jobs.report_view(uid)
        self.assertEqual([item['paragraph'] for item in view['updates']],[0])
        self.assertEqual(view['updates'][0]['quote'],'18艘')
        self.assertIn('18艘',view['chapters'][0]['paragraphs'][0]['text'])
        def post(paragraphs,key):
            headers={'Host':'127.0.0.1:9','Origin':'http://127.0.0.1:9','Content-Type':'application/json','Idempotency-Key':key}
            status,_,raw,_=app.perform('POST','/api/v2/runs/'+uid+'/revisions',headers,json.dumps(dict(paragraphs=paragraphs)).encode(),9)
            return status,json.loads(raw or b'{}')
        created=post([0],'rev-1')
        self.assertEqual(created[0],202)
        duplicate=post([0],'rev-1')
        self.assertTrue(duplicate[1]['duplicate'])
        self.assertEqual(duplicate[1]['id'],created[1]['id'])
        rejected=post([1],'rev-2')
        self.assertEqual(rejected[0],422)
        self.assertEqual(jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result'],before)
        self.assertEqual(jobs.query('SELECT paragraph,claim_id,version_id FROM report_fact_links WHERE report_id=? ORDER BY paragraph',(uid,)),links)
        child=jobs.query('SELECT result,snapshot,parent FROM research WHERE id=?',(created[1]['id'],))[0]
        self.assertEqual(child['parent'],uid)
        self.assertIsNone(child['result'])
        self.assertEqual(json.loads(child['snapshot'])['reviewParagraphs'],[0])
        prepared=report.prepare_review(dict(json.loads(before),reviewParagraphs=[0]))
        pending=[para['_row'] for section in prepared['drafts'] for para in section['paragraphs'] if not para.get('_checked')]
        self.assertEqual(pending,[0])
        with patch.object(ark,'model',side_effect=AssertionError('不应调用模型')):
            report.read_through(prepared,lambda *_:None)
        self.assertTrue(prepared['readerCheck']['completed'])


if __name__=='__main__':
    unittest.main()
