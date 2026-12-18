"""Read public source text, retaining the original search record on failure."""
import factlens.fetch.article_extract as article_extract
import html
import io
import re
import urllib.parse as url
import urllib.request as http
import urllib.error

SUFFIXES=('edu.cn','gov.cn','ac.cn','org.cn','edu.hk','edu','gov','ac.uk','ac.jp',
          'arxiv.org','worldbank.org','imf.org','nber.org','scielo.org','scielo.br',
          'people.cn','people.com.cn','xinhuanet.com','news.cn','msweekly.com',
          'agrijournal.com.cn','ce.cn','cssn.cn','un.org','oecd.org','plos.org',
          'pmc.ncbi.nlm.nih.gov','journals.openedition.org','bmcpublichealth.biomedcentral.com')
KINDS=('PDF 文本节选','网页正文节选','正文')

def permitted(link):
    if not isinstance(link,str) or not re.match(r'^https?://[A-Za-z0-9.-]+/',link):return False
    host=url.urlsplit(link).hostname or ''
    from factlens.search.media import DOMAINS
    return any(host==suffix or host.endswith('.'+suffix) for suffix in (*SUFFIXES,*DOMAINS,'reuters.com','unnews.org'))

def links(d):
    return list(dict.fromkeys(v for v in [*d.get('openLinks',[]),d.get('url')] if permitted(v)))

class Redirect(http.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not permitted(newurl) or not newurl.startswith('https://'):return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def match(title,text):
    def tokens(s):
        return set(re.findall('[a-z]{4,}',s.lower())+re.findall('(?=([一-鿿]{2}))',s))
    labels=tokens(title)
    return len(labels & tokens(text[:20000]))>=min(5,max(2,len(labels)//3))

def article(raw):
    try:s=raw.decode('utf8')
    except UnicodeError:s=raw.decode('gb18030','ignore')
    meta=re.search(r'<meta[^>]*name=["\']citation_pdf_url["\'][^>]*content=["\']([^"\']+)',s,re.I)
    pdf=html.unescape(meta[1]) if meta else ''
    s=re.sub(r'<!--.*?-->|<(script|style|nav|footer|header|aside|form|noscript)\b.*?</\1\s*>',' ',s,flags=re.S|re.I)
    body=re.search(r'<article\b[^>]*>(.*?)</article>',s,re.I|re.S)
    if body:s=body[1]
    s=re.sub(r'</t[dh]\s*>',' | ',s,flags=re.I)
    lines=[]
    for z in re.split(r'</(?:p|section|div|h[1-6]|tr|li)\s*>|<br[^>]*>',s,flags=re.I):
        line=' '.join(html.unescape(re.sub('<[^>]+>','',z)).split())
        if len(line)>=14 and line not in lines:lines.append(line)
    # Freeze column headers with each group of rows for statistical yearbooks.
    first=next((i for i,line in enumerate(lines) if re.match(r'^(?:19|20)\d{2} *[|]',line)),None)
    if first and first<10 and sum(line.count('|')>=4 for line in lines)>=6:
        header=' '.join(lines[:first])
        if len(header)<320 and '指数' in header:
            lines=[header+' '+line for line in lines[first:] if re.search('[0-9一-鿿]',line)]
    return '\n'.join(lines)[:100000],pdf

def pdf_noise(text):
    suspicious=len(re.findall(r'[#$&!"%*]{2,}',text))+text.count('�')
    return suspicious>=12 and suspicious*250>len(text)

def pdf_lines(text):
    # Line endings from embedded fonts often split a sentence or individual glyphs.
    blocks=[]
    for line in text.splitlines():
        line=' '.join(line.split())
        if not line:continue
        if blocks and len(blocks[-1])+len(line)<=450 and not re.search(r'[。！？.!?：:]$',blocks[-1]):
            space=' ' if re.search(r'[a-zA-Z0-9]$',blocks[-1]) and re.match('[a-zA-Z0-9]',line) else ''
            blocks[-1]+=space+line
        else:blocks.append(line)
    return '\n'.join(blocks)

def read_pdf(content):
    from pypdf import PdfReader
    pdf=PdfReader(io.BytesIO(content))
    pages=[];used=0
    for i,page in enumerate(pdf.pages):
        if i>=80 or used>=160000:break
        try:original=(page.extract_text() or '').strip()[:12000]
        except Exception:original=''
        if len(original)<60 or pdf_noise(original):
            try:
                alt=(page.extract_text(extraction_mode='layout') or '').strip()[:12000]
                if not pdf_noise(alt) and (pdf_noise(original) or len(alt)>len(original)):original=alt
            except Exception:pass
        txt=pdf_lines(original)
        if txt:pages.append(f'〔第 {i+1} 页〕\n'+txt)
        used+=len(txt)
    return '\n'.join(pages),len(pdf.pages)

def download(link):
    req=http.Request('https://'+link.split('://',1)[1],headers={'User-Agent':'FactLens/1.0'})
    with http.build_opener(Redirect).open(req,timeout=10) as r:
        raw=r.read(12000001)
        if len(raw)>12000000:raise ValueError('size')
        import factlens.search.public_news as public_news
        return public_news.unpack(raw,12000000),r.geturl(),r.headers.get_content_type()

def expand(d,reader=None):
    choices=[d['url']] if reader else links(d)
    reasons=[]
    tried=set()
    for _ in range(3):
        if not choices:break
        target=choices.pop(0)
        if target in tried:continue
        tried.add(target)
        try:
            raw,link,kind=(reader or download)(target)
            if raw.startswith(b'%PDF-'):
                text,count=read_pdf(raw)
                if pdf_noise(text):
                    reasons.append('PDF 疑似乱码，未采用其文本');continue
                if len(text)<350:
                    reasons.append('PDF 无足够可读文本');continue
                label='PDF 文本节选'
            elif 'html' in kind:
                text,extra=article(raw)
                text,info=article_extract.extract(raw,link,text)
                if len(text)<220 and not extra and info.links:
                    candidate=info.links[0][0]
                    if candidate not in choices and (reader or permitted(candidate)):choices.insert(0,candidate)
                head=raw[:130000].decode('utf-8','ignore')
                lang=re.search(r"""<html[^>]*?\blang=["']([a-zA-Z-]{2,12})""",head,re.I)
                if extra:
                    pdf=url.urljoin(link,extra)
                    if permitted(pdf) and pdf!=target and pdf not in choices:choices.insert(0,pdf)
                if len(text)<(220 if d.get('news_article') else 600) or not (re.search(r'[。！？]|[a-z]\. ',text) or len(re.findall(r'19\d{2} *[|]',text))>=5):
                    reasons.append('页面只有摘要或正文过短');continue
                if len(text)<len(d['text']) and text[:80] in d['text']:
                    reasons.append('与摘要重复');continue
                if re.search('访问验证|验证码|验证您是人类|access denied|captcha',text[:400],re.I):
                    reasons.append('访问受限');continue
                label='网页正文节选'
            else:
                reasons.append('格式未支持');continue
            if not match(d['title'],text):
                reasons.append('标题与正文匹配不足');continue
            if label=='网页正文节选':
                if info.byline:d['article_author']=info.byline
                if info.site:d['article_site']=info.site
                if info.date:d.update(article_time=info.date,date_basis=info.basis)
                if lang:d['article_language']=lang[1].split('-')[0].lower()
            if 'originalKind' not in d:
                d.update(originalKind=d['kind'],originalText=d['text'])
            d.update(text=text,kind=label,readUrl=link,access='已读节选')
            if label=='PDF 文本节选':
                d['pageCount']=count;return
            if not extra:return
        except urllib.error.HTTPError as e:reasons.append(f'HTTP {e.code}')
        except PermissionError:reasons.append('访问受限或站点不允许读取')
        except OSError:reasons.append('连接失败或超时')
        except ImportError:reasons.append('未安装 PDF 阅读库')
        except Exception:reasons.append('解析失败或超出大小限制')
    if not d.get('readUrl'):d['access']='、'.join(dict.fromkeys(reasons)) or '无可用的公开机构直链'
