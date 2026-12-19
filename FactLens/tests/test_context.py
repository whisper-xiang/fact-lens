from copy import deepcopy
import unittest

from factlens.library import library
from factlens.search import context, ranking, relate, steps
from scripts.benchmark_context import audit_rows
from tests.test_factsearch import Isolated


def bundle(text, subject, action, prefix='', title='', query='', quote=None):
    quote=quote or text
    doc=steps.adapt(dict(url='https://example.org/article',title=title,text=prefix+quote,
                         publisher='Daily News'),'sample')
    doc['atoms']=[dict(statement=text,quote=quote,subject=subject,action=action,
                       extraction='local',speaker='Daily News',role='媒体',claim_type='事实',
                       value='',unit='',scope='',place='',period='',base='',metric=action,
                       start=len(prefix),end=len(prefix)+len(quote),polarity='肯定')]
    b=relate.analyze([doc])
    b['queries']=[query]
    return b


class ContextTests(unittest.TestCase):
    def test_coordinated_names_require_prior_body_evidence(self):
        pair='Atlas and Orion'
        for prefix,ok in [('The portal is open. ',False),('Both tools are free. ',False),
                          ('Welcome to Atlas and Orion. ',True),
                          ('Welcome to Atlas and Orion. East and West have closed. ',False)]:
            b=bundle('Both tools support printing.','Both tools','support',prefix,pair,'Atlas')
            f=context.refine(b)['facts'][0]
            self.assertEqual(f['proposition'].startswith(pair),ok)
            if ok:
                self.assertEqual(f['context']['quote'],pair)
                self.assertEqual(f['subject'],pair)

    def test_reference_must_be_unique_and_affirmative(self):
        for prefix,ok in [('They raised the savings ratio to 8 percent. ',True),
                          ('They did not raise the savings ratio to 8 percent. ',False),
                          ('They set the savings ratio at 8 percent and the expense ratio at 4 percent. ',False)]:
            b=bundle('The company confirmed that ratio.','The company','confirmed',prefix)
            self.assertEqual('8 percent' in context.refine(b)['facts'][0]['proposition'],ok)

    def test_split_preserves_negation_and_evidence_ids(self):
        text='Amber and Pearl did not respond to a request.'
        b=bundle(text,'Amber and Pearl','respond')
        context.refine(b)
        self.assertEqual([f['subject'] for f in b['facts']],['Amber','Pearl'])
        self.assertEqual(len({s['support_id'] for s in b['supports']}),2)
        for s in b['supports']:
            self.assertIn('did not respond',s['claim']['statement'])
            self.assertEqual(s['claim']['quote'],text)
            self.assertTrue(s['claim']['multiple_actors'])
        self.assertEqual(context.refine(deepcopy(b)),b)

    def test_no_split_of_collective_or_conditional(self):
        for text in ['Amber and Pearl confirmed the purchase jointly.',
                     'Amber and Pearl acquired the warehouse.',
                     '如果公司通过了审批，启动了新项目。']:
            self.assertEqual(len(context.parts(text,'公司','通过','事实')),1)

    def test_protect_disputed_facts_and_invalid_offsets(self):
        for corrupt in (True,False):
            b=bundle('Amber and Pearl declined to comment.','Amber and Pearl','declined')
            if corrupt:
                b['facts'][0]['supports'][0]['claim']['start']=-1
            else:
                b['fact_edges']=[dict(from_fact=b['facts'][0]['fact_id'],to_fact='another')]
            self.assertEqual(context.refine(deepcopy(b)),b)

    def test_future_and_reported_speech(self):
        b=bundle('预计今年旅客数量增长。','旅客数量','增长')
        self.assertEqual(context.refine(b)['facts'][0]['kind'],'观点')
        b=bundle('研究院表示需求增加，新项目有助于缩短交付时间。','研究院','表示')
        f=context.refine(b)['facts']
        self.assertEqual([x['kind'] for x in f],['事实','观点'])
        self.assertTrue(all(x['proposition'].startswith('研究院表示') for x in f))

    def test_recover_denominator_and_detect_tampering(self):
        b=bundle('cars cost more than 5 percent extra.','cars','cost',
                 'The sample covered 120 purchases. Half of these bikes and\n')
        context.refine(b)
        f=b['facts'][0]
        self.assertIn('Half of these bikes and cars',f['proposition'])
        self.assertIn('120 purchases',f['context']['quote'])
        self.assertEqual(len(list(audit_rows(b))),1)
        f['context']['start']+=1
        with self.assertRaises(ValueError):
            list(audit_rows(b))

    def test_do_not_take_date_from_header_or_future_plan(self):
        for before,ok in [('海星队3月8日参加了比赛。',True),
                          ('海星队原定3月8日参加比赛。',False),
                          ('海星队3月8日和3月9日参加比赛。',False),
                          ('飞鸟队3月8日参加了比赛。',False)]:
            b=bundle('此次比赛是海星队首次参赛','海星队','参赛',before,quote='这是海星队首次参赛。')
            f=context.refine(b)['facts'][0]
            self.assertEqual('3月8日' in f['proposition'],ok)
            self.assertFalse(f['period'])

    def test_marginal_material_remains_available(self):
        b=bundle('Marina opened a warehouse.','Marina','opened',query='Botany')
        context.refine(b)
        view=ranking.organize(b)
        self.assertFalse(view['core'])
        self.assertEqual(len(view['order']),1)
        self.assertIn('主题关联较弱，保留在全部结果',view['info'][view['order'][0]]['reasons'])

    def test_original_relationship_and_replay(self):
        b=bundle('The month broke a record.','The month','broke','Production peaked in June 2025. ')
        parent=deepcopy(b)
        context.refine(b)
        self.assertEqual(b['facts'][0]['proposition'],'June 2025 broke a record.')
        self.assertEqual(b['facts'][0]['parent_fact'],parent['facts'][0]['fact_id'])
        self.assertEqual(b['versions'],parent['versions'])
        self.assertEqual(context.refine(deepcopy(b)),b)


class ContextStorage(Isolated):
    def test_context_is_retrievable_by_child_id(self):
        b=bundle('Both tools offer auditing.','Both tools','offer','Welcome to Amber and Pearl. ',
                 'Amber and Pearl','Amber')
        context.refine(b)
        sid=library.save_bundle('test',b,False,0,0,0,0)
        card=library.snapshot_facts(sid)['facts'][0]
        evidence=library.fact_evidence(card['id'],sid)['items'][0]
        self.assertEqual(evidence['context']['quote'],'Amber and Pearl')
        self.assertEqual(evidence['quote'],'Both tools offer auditing.')
        self.assertEqual(evidence['parent'],evidence['quote'])
