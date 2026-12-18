import unittest
import factlens.model.ark as ark
from unittest.mock import patch
class ArkTest(unittest.TestCase):
    def test_citations(self):
        a={'body':'正文','e':[100]}
        data={'sections':[dict(title='测试',paragraphs=[a,dict(a,e=[999]),dict(a,type='分歧')])]}
        with patch.object(ark,'model',return_value=data):
            c,r=ark.write('测试',[dict(kind='摘要',title='主题',text='真实存在的引文')],True,[])
        self.assertEqual(c,[['测试',[['正文',[0]]]]])
        self.assertEqual(len(r),1)
    def test_plugin(self):
        raw=[{'type':'web_search_call','action':{'query':'甲;乙'},'status':'completed'},
             {'type':'message','content':[{'text':'不能用模型回答作为原文','annotations':[
                {'type':'url_citation','url':'https://example.org/a','summary':'原始摘要'},
                {'type':'url_citation','url':'javascript:bad'},
                {'type':'url_citation','url':'https://example.org/b','title':'标题'}]}]}]
        with patch.object(ark,'model',return_value=raw):
            docs,queries=ark.plugin(['主题'],True)
        self.assertEqual(queries,['甲','乙'])
        self.assertEqual([d['text'] for d in docs],['原始摘要','标题'])
        self.assertEqual(docs[1]['kind'],'标题')
    def test_bilingual(self):
        en=dict(title='English paper',text='Original evidence '*20,url='https://doi.org/example',kind='英文摘要',source='Crossref',score=1,englishSearch=True)
        with patch.object(ark,'plugin',return_value=([],[])),patch.object(ark,'sogou',return_value=[]),patch.object(ark,'crossref',return_value=[]),patch.object(ark.international,'fetch',return_value=[en]),patch.object(ark,'model',side_effect=[dict(queries=[],english=['first query','second term']),dict(queries=[],gap='test')]):
            ds,notes,terms=ark.collect('问题',True,lambda *a:([],[]))
        self.assertEqual(ds,[en])
        self.assertEqual(len(terms),3)
        self.assertIn(0,ark.material(ds,True))
