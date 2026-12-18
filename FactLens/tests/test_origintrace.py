import json,os
from unittest.mock import patch
import factlens.search.sourcehunt as sourcehunt
import factlens.model.ark as ark
import factlens.search.factsearch as factsearch
import factlens.search.followup as followup
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.search.news as news
import factlens.search.origintrace as origintrace
from tests.test_factsearch import Isolated
from tests.test_provenance import analyse,doc

class OriginTest(Isolated):
    def test_local_guard(self):
        for host,prefix,count in [('riverworks.org','',1),('press.org','',0),('riverworks.org','来源：其他报社 ',0),('riverworks.org.press.org','',0)]:
            b=analyse(doc(host,'River Works published the result.',prefix=prefix))
            b.update(queries=['水位'],followup={})
            match=dict(id=1,kind='当事方发布',issuer='River Works')
            result=origintrace.review(b,b,lambda *a:dict(matches=[match,match,dict(match,id=True),dict(match,issuer='Unknown'),dict(match,id=7)]))
            self.assertEqual(len(result['matches']),count)
            self.assertIsNone(b['stats']['independent'])
            b['supports'][0]['claim']['start']+=1
            self.assertEqual(origintrace.review(b,b,None)['matches'],[])

    def test_tracking(self):
        b=analyse(doc('paper.org','据《河流日报》报道，今日水位上升。'))
        b['queries']=['水位']
        plan=dict(topic='水位',languages=['zh','en'],window={},queries=['水位','water level'])
        old=jobs.start_search(dict(q='水位'),'first')['id']
        jobs.query('update searches set checkpoint=? where search_id=?',(json.dumps(dict(plan=plan)),old))
        parent=library.save_bundle(old,b,False,0,0,0,0)
        body=dict(q='水位',origin_snapshot=parent,max_model_requests=7,acquire_originals=False)
        for invalid in (dict(q='其他'),dict(reread_snapshot=parent),dict(materials=[{}])):
            with self.assertRaises(ValueError):jobs.start_search(dict(body,**invalid),'bad')
        prompts=[]
        def model(prompt,material,limit,**kw):
            prompts.append(prompt)
            if prompt==sourcehunt.PROMPT:
                self.assertEqual(material['languages'],plan['languages'])
                self.assertEqual(material['targets'][0]['name'],'河流日报')
                return []
            return dict(matches=[])
        with patch.dict(os.environ,FACTLENS_OFFLINE='0',ARK_API_KEY='mock',ARK_MODEL_ID='mock'),patch.object(ark,'model',side_effect=model),patch.object(news,'discover') as first:
            uid=jobs.start_search(body,'track')['id']
            self.assertEqual(factsearch.execute(uid),'ok')
            first.assert_not_called()
            self.assertEqual(prompts[0],sourcehunt.PROMPT)
            view=jobs.search_view(uid)
            data=library.snapshot_facts(view['snapshot_id'])
            self.assertEqual(view['parent_snapshot'],parent)
            self.assertFalse(data['origins']['matches'])
            self.assertEqual(len(data['facts']),1)
            self.assertNotIn('origins',library.load_snapshot(parent))

    def test_new_origin(self):
        b=analyse(doc('riverworks.org','River Works published the result.'))
        b.update(queries=['水位'],followup={})
        result=origintrace.review(b,dict(versions=[]),lambda *a:dict(matches=[dict(id=1,kind='当事方发布',issuer='River Works')]))
        self.assertTrue(result['matches'][0]['fresh'])
        self.assertEqual(result['matches'][0]['fact'],b['facts'][0]['fact_id'])
        with self.assertRaises(jobs.Cancelled):
            followup.reviewed(b,b,lambda *a:(_ for _ in ()).throw(jobs.Cancelled()),lambda x:None,lambda:1)
