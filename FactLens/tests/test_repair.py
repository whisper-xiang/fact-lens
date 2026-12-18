import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import factlens.model.ark as ark
import factlens.research.depth as depth
import factlens.queue.jobs as jobs
import factlens.research.report as report
import factlens.research.research as research
import factlens.queue.worker as worker
from tests.test_upgrade import saved_report


class RepairTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,jobs,'DB',jobs.DB)
        jobs.DB=Path(tmp.name)/'test.db'
        jobs.init()
        self.uid='b'*32
        x=saved_report()
        x['questions'][1].update(searched=True,chapter=None,missing='不完整')
        x['sourceDrafts'][1]['paragraphs']=[]
        for k in ('rows','review','chapters'):x[k].pop()
        self.x=x
        self.raw=json.dumps(x)
        jobs.query('INSERT INTO research(id,q,state,result) VALUES (?,?,?,?)',(self.uid,x['q'],'done',self.raw))

    def test_repair_only_missing(self):
        calls=[]
        def model(prompt,material,*args):
            calls.append(prompt)
            if prompt==depth.ATOMS:return dict(facts=[dict(id='1.0',claim='文中测算为141.2亿元。',value='141.2',unit='亿元')])
            if prompt==report.WRITE:
                self.assertEqual(material['chapter'],2)
                return dict(paragraphs=[dict(body='这里采用一种测算。',ids=['1.0'])])
            if prompt==report.READER:return dict(takeaway='口径不同',intro=dict(body='摘要内容',ids=[0]))
            if prompt==report.VERIFY:
                self.assertIsNotNone(ark._hooks.get())
                self.assertEqual(len(material['paragraphs']),2)
                return dict(checks=[dict(id=p['id'],decision='保留') for p in material['paragraphs']])
            if prompt==report.TABLES:return {}
            raise AssertionError()
        run=jobs.submit_review(self.uid,'key',True)
        self.assertEqual(jobs.submit_review(self.uid,'key',True)['id'],run['id'])
        with patch.object(ark,'model',side_effect=model),patch.object(report,'lookup',side_effect=AssertionError()):
            self.assertEqual(worker.execute_run(run['run_id']),'ok')
        self.assertEqual(calls,[depth.ATOMS,report.WRITE,report.READER,report.VERIFY,report.TABLES])
        view=jobs.report_view(run['id'])
        self.assertEqual(len(view['chapters']),2)
        self.assertEqual(view['factSummary'][1]['count'],1)
        self.assertEqual(len(view['facts']),1)
        self.assertEqual(view['sources'][0]['index'],0)
        self.assertEqual(view['facts'][0]['sources'][0]['doc'],0)
        self.assertTrue(view['chapters'][0]['paragraphs'][0]['evidence'][0]['passageId'])
        self.assertEqual(jobs.get(run['id'])['result']['rows'][1]['verdict'],'保留')
        self.assertIsNone(jobs.progress(run['id'])['repairOffer'])
        self.assertEqual(jobs.query('select result from research where id=?',(self.uid,))[0]['result'],self.raw)

    def test_sentence_location_and_units(self):
        text='前文说明。  统计金额为20万元。'
        data={'2.10':['题名','正文',text]}
        key='2.'+str(10+text.index('统计'))
        diag={}
        with patch.object(ark,'model',return_value=dict(facts=[
            dict(id=key,claim='统计金额为20万元。',value='20',unit='万元'),
            dict(id=key,claim='统计金额为20万元。',value='20',unit='亿元'),
            dict(id='2.999',claim='伪造编号')])):
            facts=depth.extract({},data,research.numeric_flags,diag)
        self.assertEqual(len(facts),1)
        self.assertEqual(facts[0]['sources'][0]['quote'],'统计金额为20万元。')
        self.assertEqual(sum(diag.values()),2)

    def test_sentence_citation(self):
        text=self.x['docs'][0]['text']
        offset=text.index('这份')
        key=f'1.{offset}'
        src=dict(doc=0,offset=offset,id=key,quote=text[offset:])
        for good in (True,False):
            if not good:src['quote']='被修改的原句'
            section=dict(read=[0],issues=[],paragraphs=[],facts=[dict(sources=[src])])
            with patch.object(ark,'model',return_value=dict(paragraphs=[dict(body='关于价格',ids=[key])])):
                result=research.draft(self.x,1,report.WRITE,prepared=section)
            self.assertEqual(bool(result['paragraphs']),good)

    def test_failed_draft_preserves_facts(self):
        with patch.object(ark,'model',side_effect=[dict(facts=[dict(id='1.0',claim='文中测算为141.2亿元。')]),ark.Failure('格式不完整')]):
            section=research.draft(self.x,1,report.WRITE)
        self.assertEqual(len(section['facts']),1)
        self.assertTrue(section['writeFailed'])

    def test_body_wins_against_matching_snippet(self):
        doc=self.x['docs'][0]
        selection=research.pick([doc,dict(doc,kind='正文')],self.x['questions'][1])
        self.assertEqual(list(selection),['2.0'])
