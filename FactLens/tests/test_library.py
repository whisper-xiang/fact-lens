"""Evidence library: frozen text, separate search tokens, and five failure kinds."""
import http.client,json,sqlite3,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

import factlens.http.app as app
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.research.research as research

BODY='前文。工农剪刀差与农业剩余转移。文中测算为141·2亿元。甲𠀀乙。'
QUOTE='文中测算为141·2亿元。'
URL='https://example.com/paper'

def counts():
    return dict(docs=jobs.query('SELECT COUNT(*) AS n FROM documents')[0]['n'],
                versions=jobs.query('SELECT COUNT(*) AS n FROM document_versions')[0]['n'],
                passages=jobs.query('SELECT COUNT(*) AS n FROM passages')[0]['n'])

def paper(text,url=URL,**extra):
    base=dict(title='工农剪刀差',url=url,text=text,kind='PDF 文本节选',access='已读节选',source='机构库')
    base.update(extra)
    return base

class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
    def tearDown(self):
        jobs.DB=self.old
        self.tmp.cleanup()

    def test_default_fts_misses_inner_word(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE VIRTUAL TABLE t USING fts5(body)')
        db.execute("INSERT INTO t(body) VALUES ('工农剪刀差与农业剩余转移')")
        self.assertEqual(db.execute("SELECT count(*) FROM t WHERE t MATCH '剪刀差'").fetchone()[0],0)

    def test_search_hits_bigram_domain_term_and_decimal(self):
        library.ingest('run',dict(docs=[paper('〔第 3 页〕\n'+BODY)]))
        self.assertTrue(library.search('剪刀差'))
        self.assertTrue(library.search('141.2'))
        self.assertEqual(library.search(''),[])
        hit=library.search('剪刀差')[0]
        self.assertIn('·',hit['text'])
        self.assertLessEqual(len(hit['before']),200)
        self.assertLessEqual(len(hit['after']),200)
        self.assertEqual(hit['page'],3)
        self.assertEqual(hit['text'],hit['text'])
        version=jobs.query('SELECT text FROM document_versions')[0]['text']
        self.assertEqual(version[hit['start']:hit['end']],hit['text'])

    def test_citation_is_verbatim_and_missing_quote_has_no_page(self):
        text='〔第 3 页〕\n'+BODY
        offset=text.find(QUOTE)
        missing='完全不存在的引文'
        saved=dict(docs=[paper(text)],rows=[dict(e=[[0,QUOTE],[0,missing]],locations=[f'0.{offset}','0.999'])])
        library.ingest('run',saved)
        self.assertEqual(library.citation_span('run',1,QUOTE),QUOTE)
        self.assertIn('·',library.citation_span('run',1,QUOTE))
        self.assertIsNone(library.citation_span('run',1,missing))
        self.assertFalse(jobs.query('SELECT 1 FROM passages WHERE text=?',(missing,)))
        self.assertIn('无证据定位',[row['detail'] for row in jobs.query("SELECT detail FROM outcomes WHERE kind='未检出'")])

    def test_unicode_offsets_are_code_points(self):
        mark='甲𠀀乙'
        self.assertEqual(len(mark),3)
        library.ingest('run',dict(docs=[paper(mark)]))
        row=jobs.query('SELECT passage_id,start,end,text FROM passages')[0]
        self.assertEqual(row['text'][1], '𠀀')
        item=library.read_passage(row['passage_id'])
        self.assertEqual(item['text'],mark)
        self.assertEqual(item['text'][1],'𠀀')
        stored=jobs.query('SELECT text FROM document_versions')[0]['text']
        self.assertEqual(stored[item['start']:item['end']],mark)

    def test_repeat_ingest_and_new_version_keep_old_anchor(self):
        first=paper(BODY)
        library.ingest('old',dict(docs=[first],rows=[dict(e=[[0,QUOTE]],locations=[f'0.{BODY.find(QUOTE)}'])]))
        before=counts()
        raw_ids=jobs.query('SELECT passage_id FROM passages')
        library.ingest('old',dict(docs=[first]))
        self.assertEqual(counts(),before)
        self.assertEqual(jobs.query('SELECT passage_id FROM passages'),raw_ids)
        library.ingest('new',dict(docs=[paper(BODY+'补充说明。')]))
        self.assertEqual(counts()['docs'],before['docs'])
        self.assertEqual(counts()['versions'],before['versions']+1)
        old=jobs.query('SELECT version_id FROM run_sources WHERE run_id=?',('old',))[0]['version_id']
        new=jobs.query('SELECT version_id FROM run_sources WHERE run_id=?',('new',))[0]['version_id']
        self.assertNotEqual(old,new)
        self.assertEqual(library.citation_span('old',1,QUOTE),QUOTE)
        self.assertIn('补充说明',jobs.query('SELECT text FROM document_versions WHERE version_id=?',(new,))[0]['text'])

    def test_paste_stays_out(self):
        library.ingest('paste',dict(docs=[
            dict(title='粘贴',url='',text='工农剪刀差',source='手动导入',kind='原文'),
            dict(title='带地址的粘贴',url='https://example.com/paste',text='工农剪刀差',source='手动导入',kind='原文')]))
        self.assertEqual(counts()['docs'],0)
        self.assertEqual(library.search('剪刀差'),[])

    def test_five_failure_kinds_and_fact_status(self):
        text=BODY
        offset=text.find(QUOTE)
        saved=dict(docs=[
            paper('',url='https://example.com/title',kind='标题',title='只有题名',access=''),
            paper('只有摘要。',url='https://example.com/abs',kind='摘要',access='HTTP 404'),
            paper(text),
            dict(title='粘贴',url='',text='不入库',source='手动导入',kind='原文')],
            notes=['全文读者审稿未完成'],
            screened=[dict(chapter=0,removed=['这句被规则去掉。'])],
            review=[dict(decision='排除',reason='无依据',question=0)],
            rows=[dict(e=[[2,QUOTE]],locations=[f'2.{offset}'])],
            facts=[dict(claim='测算为141.2亿元',value='141.2',unit='亿元',origin='转引',
                        sources=[dict(doc=2,quote=QUOTE)])])
        library.ingest('run',saved)
        got=library.summary('run')
        for kind in library.FAILURES:self.assertGreater(got[kind],0,kind)
        fact=jobs.query('SELECT status,origin FROM facts')[0]
        self.assertEqual(fact['status'],'通过')
        self.assertEqual(fact['origin'],'转引')
        self.assertEqual(jobs.query("SELECT relation FROM evidence")[0]['relation'],'转引')
        self.assertEqual(jobs.query('SELECT parser,text_layer FROM document_versions WHERE kind=?',('PDF 文本节选',))[0]['text_layer'],'有文字层')
        library.ingest('run',saved)
        self.assertEqual(library.summary('run'),got)

    def test_rebuild_and_saved_json_unchanged(self):
        saved=dict(docs=[paper(BODY)],rows=[])
        uid='b'*32
        jobs.query("INSERT INTO research(id,q,created,state) VALUES (?,?,?,?)",(uid,'主题','2026-12-16T00:00:00+08:00','running'))
        jobs.save(uid,saved)
        raw=jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result']
        jobs.query('DELETE FROM passage_fts')
        self.assertEqual(library.search('剪刀差'),[])
        library.rebuild()
        self.assertTrue(library.search('剪刀差'))
        self.assertEqual(jobs.query('SELECT result FROM research WHERE id=?',(uid,))[0]['result'],raw)
        opened=jobs.get(uid)
        self.assertEqual(json.dumps(opened['result'],ensure_ascii=False),raw)
        self.assertNotIn('outcomes',opened)

    def test_keyword_rank_still_returns_original_digits(self):
        doc=paper('方法讨论很长。'*8+'\n'+QUOTE)
        picked=research.pick([doc],dict(question='测算金额是多少',need='亿元',terms=['测算','亿元']),800)
        self.assertTrue(any('141·2' in text for _i,text,_page in picked.values()))

    def test_passage_mismatch_is_not_guessed(self):
        library.ingest('run',dict(docs=[paper(BODY)]))
        pid=jobs.query('SELECT passage_id FROM passages')[0]['passage_id']
        jobs.query('UPDATE passages SET text=? WHERE passage_id=?',('被改过的片段',pid))
        item=library.read_passage(pid)
        self.assertEqual(item['detail'],'定位不一致')
        self.assertNotIn('text',item)

    def test_http_library_and_passage(self):
        library.ingest('run',dict(docs=[paper('〔第 3 页〕\n'+BODY)]))
        pid=library.search('141.2')[0]['passageId']
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            port=server.server_address[1]
            base=f'http://127.0.0.1:{port}'
            with urlopen(base+'/api/v2/library?q='+'141.2') as res:
                hits=json.load(res)
            self.assertEqual(hits[0]['text'].count('141·2'),1)
            with urlopen(base+'/api/v2/passages/'+pid) as res:
                body=json.load(res)
            self.assertEqual(body['text'],hits[0]['text'])
            self.assertEqual(body['page'],3)
            conn=http.client.HTTPConnection('127.0.0.1',port)
            conn.request('GET','/api/v2/library?q=x',headers={'Host':'evil.example'})
            self.assertEqual(conn.getresponse().status,403)
        finally:
            server.shutdown()
