import json,os,unittest
from unittest.mock import patch
import factlens.model.ark as ark
import factlens.search.atoms as atoms
import factlens.search.channels as channels
import factlens.search.factsearch as factsearch
import factlens.fetch.fulltext as fulltext
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.search.news as news
import factlens.search.relate as relate
import factlens.search.steps as steps
from tests.test_factsearch import Isolated


def record(text):
    return steps.adapt(dict(text=text,title='新闻报道',url='https://example.edu/story',published='2026-04-12'),'RSS')


class SearchPipeline(Isolated):
    def test_calendar_and_language(self):
        def fake(prompt,inputs,limit):
            self.assertIn('window',inputs)
            return {'queries':{'zh':'学校停课','en':'2023 School closures','ja':'学校休校'}}
        planned=news.plan(dict(q='学校停课',languages=['zh','en','ja'],window={'start':'2026-04-11'}),fake)
        self.assertEqual(planned['queries'],['学校停课','School closures','学校休校'])
        self.assertTrue(news.within('2026年04月12日 09:00:00(CST) 星期日',planned['window']))
        self.assertFalse(news.within('Tue, 12 Dec 2023 00:00:00 GMT',planned['window']))
        self.assertFalse(news.within('2026-04-11T00:30:00+08:00',{'start':'2026-04-11T00:00:00Z'}))

    def test_irrelevant_and_summary(self):
        p={'window':{'start':'2026-04-11'},'queries':['降雨预警']}
        data=[record('与检索主题无关的公司营收。'),dict(record('降雨预警解除，详情见报道。'),published='2023-01-01'),
              record('气象部门宣布解除降雨预警。')]
        with patch.object(fulltext,'expand') as get:
            found,n=news.acquire(data,p)
        self.assertEqual((len(found),n,get.call_count),(1,2,1))
        self.assertEqual(found[0]['body_state'],'摘要')
        self.assertFalse(relate.analyze(found)['facts'])

    def test_grounding(self):
        text='这一段没有引文。\n甲公司营业收入达100亿元。'
        d=record(text)
        raw=dict(line=2,quote='甲公司营业收入达100亿元。',subject='甲公司',text='甲公司营业收入100亿元。',action='收入',type='数据',value='100',unit='亿元')
        pieces=atoms.passages(text,'收入')
        c=atoms.validate(raw,pieces,d)
        self.assertEqual(text[c['start']:c['end']],raw['quote'])
        for change in [dict(text='营收101亿元'),dict(unit='万元'),dict(quote='凭空编造的所谓引文。'),dict(type='观点',speaker='')]:
            self.assertIsNone(atoms.validate(dict(raw,**change),pieces,d))
        docs=[]
        for i,(entity,unit,n) in enumerate([('甲公司','亿元',100),('乙公司','亿元',100),('丙公司','人',24)]):
            line=f'{entity}统计结果为{n}{unit}。'
            doc=dict(record(line),url=f'https://example.edu/{i}')
            atom=atoms.validate(dict(raw,line=1,quote=line,text=line,subject=entity,value=str(n),unit=unit),[(0,line,None)],doc)
            docs.append(dict(doc,atoms=[atom]))
        result=relate.analyze(docs)
        self.assertEqual(len(result['facts']),3)
        self.assertFalse(result['fact_edges'])

    def test_budget_cache_and_snapshot(self):
        q='学校停课'
        original='The county announced school closures on Monday.'
        doc=record(original)
        def call(prompt,payload,limit,**kw):
            if prompt==news.PLAN:return dict(queries={'en':'school closures'})
            if prompt==atoms.PROMPT:return dict(items=[dict(doc=1,line=1,quote=original,subject='县政府',action='宣布',text='县政府宣布学校停课。',type='事实',translation='该县周一宣布学校停课。')])
            self.fail('unexpected call')
        with patch.dict(os.environ,ARK_API_KEY='mock',ARK_MODEL_ID='mock',FACTLENS_OFFLINE='0'),patch.object(news,'discover',return_value=([doc],{})),patch.object(news,'acquire',side_effect=lambda items,p:([dict(doc)],0)),patch.object(ark,'model',side_effect=call) as model:
            for k in ('a','b'):
                job=jobs.start_search(dict(q=q,languages=['en'],max_model_requests=2),k)
                self.assertEqual(factsearch.execute(job['id']),'ok')
                view=jobs.search_view(job['id'])
                sid=view['snapshot_id']
                fid=library.snapshot_facts(sid)['facts'][0]['id']
                self.assertEqual(library.fact_evidence(fid,sid)['items'][0]['quote'],original)
                self.assertEqual(view['budget']['spent'],2 if k=='a' else 1)
            self.assertEqual(model.call_count,3)
            self.assertFalse(library.fact_evidence('missing',sid))
            self.assertRaises(ValueError,jobs.start_search,dict(q=q,max_model_requests=100),'bad')

    def test_news_does_not_inherit_unrelated_evidence(self):
        a=record('有关机构表示暂无数据。')
        b=dict(record('A statement about an unrelated issue.'),url='https://example.edu/b',via=a['url'])
        a['atoms']=[dict(statement='机构表示暂无数据。',claim_type='事实',subject='机构',scope='',period='',action='表示',value='',unit='',quote=a['text'],start=0,end=len(a['text']),speaker='机构',metric='',base='',role='机构',place='',polarity='否定')]
        b['atoms']=[]
        self.assertEqual(len(relate.analyze([a,b])['supports']),1)

    def test_public_reader(self):
        import factlens.search.public_news as public_news
        for bad in ('https://user@example.org/a','https://host.example:81/a','http://localhost/a','https://127.0.0.1/'):
            with self.assertRaises(ValueError):public_news.target(bad)
        with patch.object(public_news.socket,'getaddrinfo',return_value=[(0,0,0,0,('127.0.0.1',443))]):
            with self.assertRaises(ValueError):public_news.public_address('example.org')
        with patch.object(public_news,'public_address',return_value='1.1.1.1'),patch.object(public_news,'fetch',return_value=(200,{},b'User-agent: *\nDisallow: /')) as get:
            with self.assertRaises(PermissionError):public_news.read('https://example.org/news')
            self.assertEqual(get.call_count,1)

    def test_title_has_no_facts(self):
        r=steps.adapt(dict(title='某地新增道路300公里',text='某地新增道路300公里'),'GDELT')
        b=relate.analyze([r])
        self.assertFalse(b['facts'])
        self.assertTrue(b['clues'])
