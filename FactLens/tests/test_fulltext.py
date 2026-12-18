import unittest
from unittest.mock import patch
import factlens.fetch.fulltext as fulltext
import factlens.research.research as research
import factlens.http.app as app
from tests.test_research import doc

class FullTextTest(unittest.TestCase):
    def test_oa(self):
        link='https://library.example.edu/file.pdf'
        item=dict(title='Open data',doi='https://doi.org/10.0/example',publication_date=None,
            best_oa_location=dict(is_oa=True,pdf_url=link))
        found=app.papers(dict(results=[item]))
        docs=[doc(url=item['doi'])]
        research.merge(docs,found)
        self.assertEqual(fulltext.links(docs[0]),[link])
        self.assertEqual(docs[0]['kind'],'摘要')

    def test_domain(self):
        for url in ['http://localhost/', 'https://library.edu.example.org/a',
                    'https://example.edu@bad.org/pdf','https://example.edu:9876/data']:
            self.assertFalse(fulltext.permitted(url))

    def test_pdf_behind_metadata(self):
        url='https://scholar.example.edu/paper'
        pdf='https://scholar.example.edu/doc.pdf'
        page=b'<meta name="citation_pdf_url" content="/doc.pdf"/>'
        original=doc('Only an abstract',url=url,title='Trade and Agricultural Price Reform')
        pdftext='〔第 8 页〕\nTrade and Agricultural Price Reform. '+('These are the findings. '*40)
        with patch.object(fulltext,'download',side_effect=[(page,url,'text/html'),(b'%PDF-a',pdf,'application/pdf')]),patch.object(fulltext,'read_pdf',return_value=(pdftext,8)):
            fulltext.expand(original)
        self.assertEqual(original['readUrl'],pdf)
        self.assertEqual(original['originalText'],'Only an abstract')
        self.assertEqual(next(research.parts(original['text']))[2],8)

    def test_english(self):
        url='https://example.edu/data'
        raw='<article><p>Industrial policy and labor markets. '+('Evidence in the article. '*40)+'</p><script>no</script></article>'
        original=doc(url=url,title='Industrial policy and labor markets')
        with patch.object(fulltext,'download',return_value=(raw.encode(),url,'text/html')):
            fulltext.expand(original)
        self.assertEqual(original['kind'],'网页正文节选')
        self.assertNotIn('script',original['text'])

    def test_mismatch(self):
        original=doc(url='https://example.edu/data',title='Agricultural Price Reform')
        with patch.object(fulltext,'download',return_value=(b'Different webpage. '*60,original['url'],'text/html')):
            fulltext.expand(original)
        self.assertEqual(original['kind'],'摘要')
        self.assertIn('匹配不足',original['access'])
    def test_pdf_noise(self):
        self.assertTrue(fulltext.pdf_noise('本期数据$##% 数字缺失。'*16))
        self.assertFalse(fulltext.pdf_noise('样本增加了10%。'*16))
        self.assertEqual(fulltext.pdf_lines('价格\n转移。\nPrice\nscissors.'),'价格转移。\nPrice scissors.')
