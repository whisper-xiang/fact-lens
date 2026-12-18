import unittest, json
import factlens.http.app as app
from unittest.mock import patch

@patch("factlens.model.ark.configured",return_value=False)
class Tests(unittest.TestCase):
    @patch.object(app,"key",None)
    def test_rules(self,_):
        x=app.run({'q':'测试','paste':'价格20元。价格25元。\n---\n价格20元。我们实测通过。作者认为合理。更正上文。'})
        self.assertEqual([r['type'] for r in x['rows']],['事实','分歧','实测','观点','修正'])
        self.assertEqual(len(x['rows'][0]['e']),2)
    def test_quotes(self,_):
        rows=[dict(text=t,e=[[0,t]],type='事实') for t in ['原文','虚构']]
        with patch.object(app,'key','dummy'),patch.object(app,'request',return_value=dict(choices=[dict(message=dict(content=json.dumps(dict(rows=rows))))])):
            x=app.run({'q':'测试','paste':'原文'})
            self.assertEqual(x['mode'],'AI 分析')
            self.assertEqual(len(x['rows']),1)
if __name__=='__main__':
    app.key=None
    unittest.main()
