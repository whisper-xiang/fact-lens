"""Bounded search across public indexes. Results are leads, never evidence."""
import html
import os
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

import factlens.search.channels as channels
import factlens.queue.jobs as jobs
import factlens.search.public_news as public_news
import factlens.research.research as research

ENDPOINTS = {
    'Yahoo JP': ('https://search.yahoo.co.jp/search', 'p'),
    '360': ('https://www.so.com/s', 'q'),
    'Bing Web': ('https://www.bing.com/search', 'q'),
}


def parse(engine, raw):
    if engine == 'Bing Web':
        return channels.parse_feed(raw, engine)[:10]
    page = raw.decode('utf-8', 'replace')
    if engine == 'Yahoo JP':
        region = re.search(r'<div\b[^>]*id=["\']web["\'][^>]*>.*?<ol\b[^>]*>(.*?)</ol>', page, re.I | re.S)
        blocks = re.findall(r'<li\b[^>]*>\s*(<a\b.*?</a>)', region[1], re.I | re.S) if region else []
        attr = 'href'
    else:
        blocks = re.findall(r'<h3\b[^>]*res-title[^>]*>(.*?)</h3>', page, re.I | re.S)
        attr = 'data-mdurl'
    hits = []
    for block in blocks[:12]:
        link = re.search(r'\s'+attr+r'=["\']([^"\']+)["\']', block, re.I)
        if link:
            title = html.unescape(re.sub('<[^>]*>', '', block)).strip()
            hits.append(dict(title=title[:300], url=html.unescape(link[1])))
    if not hits and re.search(r'captcha|验证码|安全验证|ロボット確認', page, re.I):
        raise PermissionError()
    return hits


def fetch(engine, query):
    endpoint, key = ENDPOINTS[engine]
    params = {key:query}
    if engine == 'Bing Web':
        params['format'] = 'rss'
    req = Request(endpoint+'?'+urlencode(params), headers={'User-Agent':'FactLens/1.0'})
    with urlopen(req, timeout=8) as response:
        raw = public_news.unpack(response.read(1500001), 1500000)
    return parse(engine, raw)


def relevant(hit, query, plan):
    link = hit['url']
    host, _ = public_news.target(link)
    if query.startswith('site:'):
        zone = query.split()[0][5:].lower()
        if host != zone and not host.endswith('.'+zone):
            return False
    if any(host == urlsplit(endpoint).hostname for endpoint, _ in ENDPOINTS.values()):
        return False
    path = urlsplit(link).path
    if path == '/' and not urlsplit(link).query:
        return False
    if query.startswith('site:'):
        quoted = re.findall(r'"([^"]+)"',query)
        if quoted and any(term.casefold() in hit['title'].casefold() for term in quoted):
            return True
    words = research.tokens(hit['title']+' '+urlsplit(link).path)
    # Require event overlap rather than a match on the actor or the year alone.
    for q in plan.get('queries') or [plan['topic']]:
        terms = {w for w in research.tokens(q) if not w.isdigit()}
        if terms and len(terms & words) >= min(2, len(terms)):
            return True
        if not terms and q.lower() in hit['title'].lower():
            return True
    return False


class Router:
    def __init__(self, plan, sid, limit, known=(), provider=None):
        self.plan, self.sid = plan, sid
        self.remaining = max(0, limit)
        self.seen = {research.identity(d) for d in known if d.get('url')}
        self.provider = provider or fetch
        self.offline = provider is None and os.getenv('FACTLENS_OFFLINE') == '1'
        self.disabled = set()
        self.audit = []
        self.tried = set()
        self.pending = {}

    def run(self, actors, reserve=0):
        """One attempt per actor before retries. Every request consumes a slot."""
        rows = []
        if self.offline:
            return rows
        queue = []
        for a in actors:
            previous = self.pending.get(a['query'], ('',0))
            if previous[1] < 2:
                queue.append((a, *previous))
        while queue and self.remaining > reserve:
            actor, reason, count = queue.pop(0)
            query = actor['query']
            order = ['360','Yahoo JP','Bing Web'] if re.search('[一-鿿]',query) else ['Yahoo JP','360','Bing Web']
            engine = next((e for e in order if e not in self.disabled and (e,query) not in self.tried), None)
            if not engine:
                continue
            self.tried.add((engine,query))
            self.remaining -= 1
            accepted = []
            raw_count = 0
            try:
                hits = self.provider(engine, query)[:12]
                raw_count = len(hits)
                duplicates = 0
                for hit in hits:
                    try:
                        if not isinstance(hit,dict) or not isinstance(hit.get('title'),str) or not relevant(hit, query, self.plan):
                            continue
                        key = research.identity(hit)
                    except (ValueError, KeyError, TypeError):
                        continue
                    if key in self.seen:
                        duplicates += 1
                        continue
                    self.seen.add(key)
                    accepted.append(dict(url=hit['url'],title=hit['title'],source='参与方补搜',engine=engine,
                                         actor=actor['name'],rank=len(accepted),focused=query.startswith('site:')))
                if accepted:
                    state = '成功' if len(accepted)+count >= 2 else '候选不足'
                else:
                    state = '仅重复' if duplicates else ('无相关结果' if hits else '无结果')
            except jobs.Cancelled:
                raise
            except Exception as exc:
                code = getattr(exc,'code',None)
                if code in (403,429) or isinstance(exc,PermissionError):
                    self.disabled.add(engine)
                    state = '限流' if code == 429 else '访问受限'
                else:
                    state = '超时' if 'timed out' in str(exc).lower() or isinstance(exc,TimeoutError) else '渠道失败'
            channels._log(self.sid,engine,'全球',actor['role'],'',query,state,len(accepted))
            self.audit.append(dict(actor,engine=engine,state=state,hits=len(accepted),raw=raw_count,fallback=reason))
            rows.extend(accepted)
            self.pending[query] = (engine+' · '+state,count+len(accepted))
            if count+len(accepted)<2:
                queue.append((actor,engine+' · '+state,count+len(accepted)))
        return rows
