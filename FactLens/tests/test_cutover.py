import hashlib,json,sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
import factlens.queue.jobs as jobs
import factlens.library.library as library
import scripts.migrate as migrate
import factlens.research.research as research

class CutoverTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,jobs,'DB',jobs.DB)
        jobs.DB=Path(tmp.name)/'db'
        jobs.init()
        self.doc=dict(title='原作',url='https://example.org/source',kind='正文',text='农业剩余的测算需要说明价格基期与比较对象。')
        self.saved=dict(q='农业剩余',docs=[self.doc],rows=[dict(body='摘要',part='intro',e=[[0,self.doc['text']]])])
        jobs.query("INSERT INTO research(id,q,state,result) VALUES ('1','农业剩余','done',?)",(json.dumps(self.saved),))
        self.backup=jobs.DB.parent/'copy'
        with closing(sqlite3.connect(jobs.DB)) as db,closing(sqlite3.connect(self.backup)) as target:
            db.backup(target)
        (jobs.DB.parent/'sha256.txt').write_text(hashlib.sha256(self.backup.read_bytes()).hexdigest())

    def test_repeat_migration(self):
        for _ in range(2):
            migrate.migrate(self.backup)
            self.assertEqual(jobs.query('SELECT COUNT(*) n FROM passage_fts')[0]['n'],1)
            self.assertEqual(library.citation_span('1',1,self.doc['text']),self.doc['text'])
        self.assertEqual(jobs.report_view('1')['intro'],'摘要')

    def test_stale_backup(self):
        jobs.query("UPDATE research SET stage='changed'")
        with self.assertRaises(ValueError):migrate.migrate(self.backup)
        self.assertFalse(jobs.query('SELECT * FROM run_sources'))

    def test_archive_reuse(self):
        library.ingest('1',dict(docs=[self.doc,dict(self.doc,url='https://example.org/private',source='手动导入'),
                                    dict(self.doc,url='https://example.org/summary',kind='摘要')]))
        question=dict(terms=['农业剩余'],question='如何测算农业剩余',need='价格基期',hits=[])
        for initial,key in [([], 'added'),([dict(self.doc)],'shared'),([dict(self.doc,kind='摘要',text='短摘要')],'upgraded')]:
            x=dict(q='农业剩余',questions=[question],docs=initial)
            library.enrich(x)
            self.assertEqual(len(x['docs']),1)
            self.assertEqual(x['libraryStats'][key],1)
            self.assertEqual(research.pick(x['docs'],question)['1.0'][1],self.doc['text'])
            library.ingest('2',x)
            self.assertEqual(jobs.query("SELECT version_id FROM run_sources WHERE run_id='2'")[0]['version_id'],x['docs'][0]['libraryVersion'])
        live=dict(self.doc,text='新的公开全文')
        x=dict(q='农业剩余',docs=[live.copy()])
        library.enrich(x)
        self.assertEqual(x['docs'],[live])

    def test_repeated_stem(self):
        original=dict(self.doc,text='价格剪刀差的测算必须交代采用何种基期。')
        library.ingest('1',dict(docs=[original,dict(original,url='https://mirror.test/one')]))
        x=dict(q='工农剪刀差',questions=[dict(terms=['比价剪刀差','价值剪刀差'])],docs=[])
        library.enrich(x)
        self.assertEqual(x['libraryStats']['added'],1)
        self.assertEqual(x['docs'][0]['text'],original['text'])

    def test_atom_offsets(self):
        import factlens.research.depth as depth
        quote='按同一口径测算的农业剩余总量'
        evidence={'10.120':['标题','正文',quote]}
        self.assertEqual(depth._exact_source('10.12',quote,evidence),'10.120')
        self.assertIsNone(depth._exact_source('11.12',quote,evidence))
        self.assertIsNone(depth._exact_source('10.12',quote+'。',evidence))
        evidence['10.550']=evidence['10.120']
        self.assertIsNone(depth._exact_source('10.12',quote,evidence))

    def test_partial_draft(self):
        import factlens.model.ark as ark
        item=dict(body='有依据的一段。',ids=['1.0'])
        text='{"paragraphs":['+json.dumps(item)+', {"body":"不完整'
        self.assertEqual(ark.complete_paragraphs(text),[item])
        self.assertEqual(ark.complete_paragraphs('{"checks":['+json.dumps(item)),[])
        self.assertEqual(ark.complete_paragraphs('{"paragraphs":[{"body":"缺少引用"}'),[])
