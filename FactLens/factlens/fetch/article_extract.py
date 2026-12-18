"""Read public embedded article data without executing scripts or following external contexts."""
import html
import json
import re
import socket
import ssl
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urldefrag


def failure(exc):
    code = getattr(exc, 'code', None)
    if code:
        return {401:'需要登录',403:'访问受限',404:'地址失效',410:'地址失效',429:'限流'}.get(code,'服务器错误' if code>=500 else '请求失败')+f' · HTTP {code}'
    reason = getattr(exc,'reason',exc)
    if isinstance(reason,ssl.SSLCertVerificationError):return '证书校验失败'
    if isinstance(reason,ssl.SSLError):return 'TLS 连接失败'
    if isinstance(reason,socket.gaierror):return '域名解析失败'
    if isinstance(reason,TimeoutError):return '连接或读取超时'
    if isinstance(reason,PermissionError):return '访问受限'
    if isinstance(reason,OSError):return '网络连接失败'
    if str(exc)=='size':return '文件超过限制'
    return '读取失败'


def iso(value):
    if not isinstance(value,str):return ''
    value=value.strip().replace('/','-')
    if not re.fullmatch(r'20\d\d-\d\d-\d\d(?:[T ][\d:.+Z-]{5,25})?',value):return ''
    try:datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError:return ''
    return value


def name(value):
    if isinstance(value,list):return '、'.join(filter(None,map(name,value[:4])))[:120]
    if isinstance(value,dict):value=value.get('name')
    return value.strip()[:120] if isinstance(value,str) else ''


class Article(HTMLParser):
    def __init__(self,raw,link):
        super().__init__()
        self.url=link
        self.body=self.byline=self.site=self.date=self.basis=self.method=''
        self.links=[]
        self.script=None
        self.blocked=False
        self.video=False
        self.references=[]
        try:page=raw.decode('utf-8-sig')
        except UnicodeError:page=raw.decode('gb18030','ignore')
        if re.search(r'(?i)"isAccessibleForFree"\s*:\s*"?false',page):raise PermissionError()
        self.feed(page[:1500000])
        if self.blocked:raise PermissionError()

    def stamp(self,value,basis):
        if not self.date and iso(value):
            self.date,self.basis=iso(value),basis

    def same_site(self,value):
        if not isinstance(value,str) or not value:return ''
        try:
            url=urldefrag(urljoin(self.url,value))[0]
            u=urlsplit(url)
            if u.scheme=='https' and u.netloc==u.hostname and u.hostname==urlsplit(self.url).hostname:
                return url
        except ValueError:pass
        return ''

    def alternative(self,value,kind):
        url=self.same_site(value)
        if url and url!=self.url and url not in [x[0] for x in self.links]:
            self.links.append((url,kind))

    def handle_starttag(self,tag,attrs):
        a={k:v or '' for k,v in attrs}
        key=(a.get('property') or a.get('name') or a.get('itemprop') or '').lower()
        content=a.get('content','')
        if tag=='meta':
            if key in ('article:published_time','datepublished','publication_date','publishdate','pubdate','publisheddate','citation_publication_date','dcterms.issued'):
                self.stamp(content,key)
            if key in ('author','citation_author','byl'):self.byline=name(content)
            if key=='og:type' and content.lower().startswith('video'):self.video=True
            if key=='og:site_name':self.site=name(content)
            if key=='citation_pdf_url':self.alternative(content,'引用 PDF')
        elif tag=='time' and (key=='datepublished' or 'pubdate' in a or 'published' in a.get('class','').split()):
            self.stamp(a.get('datetime'),'time · published')
        elif tag=='link':
            rel=a.get('rel','').lower().split()
            if 'canonical' in rel:self.alternative(a.get('href'),'规范地址')
            if 'amphtml' in rel:self.alternative(a.get('href'),'轻量原文')
            if 'alternate' in rel and a.get('type') in ('application/pdf','text/html') and not a.get('hreflang'):
                self.alternative(a.get('href'),'同站替代版本')
        elif tag=='a':
            link=self.same_site(a.get('href'))
            if link and len(self.references)<300:self.references.append(link)
            if link and urlsplit(link).path.lower().endswith('.pdf') and ('download' in a or a.get('type')=='application/pdf'):
                self.alternative(link,'站内 PDF 附件')
        elif tag=='script':
            self.script='json-ld' if a.get('type','').lower()=='application/ld+json' else ('pageProps' if a.get('id')=='__NEXT_DATA__' else None)

    def handle_endtag(self,tag):
        if tag=='script':self.script=None

    def handle_data(self,text):
        if not self.script or len(text)>1000000:return
        try:data=json.loads(text)
        except (ValueError,RecursionError):return
        if self.script=='pageProps':
            if not isinstance(data,dict) or not isinstance(data.get('props'),dict):return
            props=data['props'].get('pageProps')
            if not isinstance(props,dict):return
            data=props.get('article',props)
        if isinstance(data,dict) and '@graph' in data:data=data['@graph']
        for node in (data if isinstance(data,list) else [data])[:50]:
            if not isinstance(node,dict):continue
            types=node.get('@type','')
            if not isinstance(types,list):types=[types]
            if self.script=='json-ld' and not any(str(t).endswith(('Article','Report','Posting')) for t in types):continue
            if str(node.get('isAccessibleForFree','')).lower()=='false' or node.get('isPaywalled') is True:
                self.blocked=True
                continue
            if node.get('url') and self.url:
                own=self.same_site(node['url'])
                if not own or urlsplit(own).path.rstrip('/')!=urlsplit(self.url).path.rstrip('/'):continue
            self.stamp(node.get('datePublished') or node.get('publishedAt'),self.script+' · 发布日期')
            self.byline=self.byline or name(node.get('author'))
            self.site=self.site or name(node.get('publisher'))
            body=node.get('articleBody') or (node.get('body') if self.script=='pageProps' else '')
            if isinstance(body,str) and not self.body:
                self.body=html.unescape(re.sub(r'<[^>]{1,500}>',' ',body)).strip()[:100000]
                self.method=self.script


def extract(raw,link,visible):
    info=Article(raw,link)
    if re.search('验证码|access denied|captcha|访问验证',visible[:400],re.I):raise PermissionError()
    if len(info.body)>=180 and (len(visible)<220 or len(info.body)>2*len(visible)):
        return info.body,info
    if (info.video and len(visible)<500 and not re.search(rb'<(?:article|main)\b',raw,re.I)) or (
        len(visible)<500 and len(re.findall(r'privacy|copyright|terms|advertise|contact us|developers|登录|隐私政策|联系我们',visible,re.I))>=4):
        visible=''
    info.method='HTML'
    return visible,info
