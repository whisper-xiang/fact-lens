import copy
import unittest
from importlib.util import find_spec
from unittest.mock import patch

from factlens.library import library
from factlens.model import ark
from factlens.queue import jobs
from factlens.search import atoms, local_atoms, reading, relate, steps
from scripts.benchmark_atomic import replay
from tests.test_factsearch import Isolated


def article(text):
    return steps.adapt(dict(url='https://example.org/release', text=text, publisher='News',
                            title='Orchid Labs',published='2023-01-02'), 'test')


PLAN=dict(topic='Orchid Labs', queries=['Orchid Labs'])


class Integrity(unittest.TestCase):
    def test_numbers_are_not_statements(self):
        for subject,action,statement in [('数量','变化','增长18%'), ('18%','变化','增长18%'),
                                         ('机构','发布','2025-01-02 数量 18%')]:
            self.assertFalse(local_atoms.complete(subject,action,statement))

    def test_model_must_keep_qualification(self):
        for quote in ('据报道，星河公司销售额增长了18%。','星河公司销售额并未增长18%。',
                      '星河公司预计销售额增长18%。'):
            raw=dict(line=1,quote=quote,subject='星河公司',action='增长',type='数据',text='星河公司销售额增长18%。')
            self.assertIsNone(atoms.validate(raw,[(0,quote,None)],article(quote)))

    def test_no_publication_date_or_ambiguous_day(self):
        self.assertEqual(local_atoms.day('2019-02-29'),'')
        self.assertEqual(local_atoms.day('2025年3月4日至2025年3月8日'),'')
        self.assertEqual(local_atoms.day('On March 5, 2025, the store closed.'),'2025-03-05')

    def test_missing_parser_leaves_clue(self):
        with patch.object(local_atoms,'parser',side_effect=ImportError):
            b=relate.analyze([article('Orchid Labs reported sales growth of 18%.')])
        self.assertFalse(b['facts'])
        self.assertTrue(b['clues'])

    def test_no_model_input_from_headlines(self):
        d=dict(article('Orchid Labs reported sales growth of 18%.'),body_state='摘要')
        self.assertEqual(local_atoms.recover([d],PLAN),0)
        self.assertNotIn('atoms',d)


@unittest.skipUnless(all(find_spec(p) for p in ('spacy','zh_core_web_sm','en_core_web_sm')),
                     'install requirements-local.txt for parser integration')
class LocalExtraction(Isolated):
    def test_multiple_subjects_with_exact_offsets(self):
        d=article('Orchid Labs opened two factories, and Maple Foods closed one warehouse.')
        self.assertEqual(local_atoms.recover([d],dict(topic='Orchid Labs Maple Foods')),2)
        self.assertEqual({a['subject'] for a in d['atoms']},{'Orchid Labs','Maple Foods'})
        for a in d['atoms']:
            self.assertEqual(a['quote'],d['text'][a['start']:a['end']])
            self.assertNotEqual(a['quote'],d['text'])
            self.assertEqual(a['period'],'')

    def test_zh_shared_subject(self):
        d=article('市教育局发布了新规，取消了入学考试。')
        local_atoms.recover([d],{})
        self.assertEqual({a['statement'] for a in d['atoms']},{'市教育局发布了新规。','市教育局取消了入学考试。'})
        self.assertTrue(all(a['quote']==d['text'] for a in d['atoms']))

    def test_zh_quantity_and_date(self):
        d=article('2025年3月4日，星河公司营业收入增长了18%。')
        local_atoms.recover([d],{})
        c=d['atoms'][0]
        self.assertEqual((c['subject'],c['period'],c['value'],c['unit']),('星河公司营业收入','2025-03-04','18','%'))

    def test_modality_and_context(self):
        for sentence,key,value in [('did not increase sales by 17%.','polarity','否定'),
                                   ('expects revenue to grow by 17%.','claim_type','观点'),
                                   ('increased that amount by 17%.','needs_context',True)]:
            d=article('Orchid Labs '+sentence)
            local_atoms.recover([d],PLAN)
            self.assertEqual(d['atoms'][0][key],value)

    def test_failure_and_rejected_batch_do_not_poison_cache(self):
        for error in (ark.Failure('AccountOverdueError'),None):
            d=article('Orchid Labs reported sales growth of 18%.')
            def model(*args):
                if error:raise error
                return dict(items=[dict(doc=1,line=1,text='18%')])
            stats=atoms.extract([d],PLAN,model,lambda _:None)
            self.assertEqual(stats['local'],1)
            self.assertTrue(d['unread'])
            self.assertFalse(jobs.query('select * from extract_cache'))
            b=relate.analyze([d])
            self.assertFalse(local_atoms.structure(b)[0]['issues'])
            sid=library.save_bundle('trial',b,False,0,0,0,0)
            card=library.snapshot_facts(sid)['facts'][0]
            self.assertIn('候选',card['status'])
            self.assertEqual(card['value'],'18')
            b['facts'][0]['supports'][0]['claim']['start']+=1
            self.assertTrue(local_atoms.structure(b)[0]['issues'])

    def test_replay_quarantines_only_bare_percentages(self):
        d=article('Orchid Labs reported sales growth of 18%.')
        with patch.object(local_atoms,'recover',return_value=0):
            base=relate.analyze([dict(d,atoms=[])])
        v=base['versions'][0]
        c=relate.claims_from(v)[0]
        v.pop('atoms')
        base['facts']=[dict(fact_id='old',subject='',action='',metric='数量',kind='数据',unit='%',
                            proposition='数量 18%',supports=[dict(claim=c,fact_id='old')])]
        base['claims']=[c]
        base['queries']=PLAN['queries']
        original=copy.deepcopy(base)
        updated=replay(base,PLAN['topic'])
        self.assertEqual(base,original)
        self.assertEqual(updated['recall']['retired'],1)
        self.assertEqual(updated['clues'][0]['title'],'数量 18%')
        self.assertEqual(updated['facts'][0]['proposition'],d['text'])
        again=replay(updated,PLAN['topic'])
        self.assertEqual(len(again['facts']),1)
        self.assertEqual(again['recall']['added'],0)
