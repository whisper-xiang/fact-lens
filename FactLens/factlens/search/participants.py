"""Build bounded actor queries from article evidence. No benchmark or publisher directory."""
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen
import factlens.search.channels as channels
import factlens.queue.jobs as jobs
import factlens.search.public_news as public_news
import factlens.research.research as research

ORG = re.compile(r'\b(?:[A-Z][A-Za-z&-]+ |of |for |and ){1,5}(?:Association|Administration|Agency|Authority|Committee|Commission|Ministry|Council|Bureau|Foundation|Institute|Corporation|Department|Observatory|Laboratory|University|Bank)(?: of (?:[A-Z][a-z-]+ ?){1,3})?\b')
ATTR = re.compile(r'\b(?:according to|reported by|told|from|developed by|published by|confirmed to) (?:the )?([A-Z][\w-]+(?: [A-Z][\w-]+){0,3})')
COMPANY = re.compile(r'(?:由|是|为|来自|据|联合|与|、|，|。|^)([一-鿿]{2,15}?(?:有限公司|研究院|研究所|管理局|委员会|实验室|集团|协会))(?=自主|研制|研发|设计|发布|牵头|负责|提供|参与|制造|[，。：、\s])')
ACRONYM = re.compile(r'\b[A-Z]{3,7}\b')
IGNORE = re.compile(r'^(?:The|And|For|Of|US|I|In|By|On|Today|This|It|We|You|All|More|New|News|Live|Press|December|January|February|March|April|May|June|July|August|September|October|November|PDF|HTML|UTC|EST|PST|USD|CEO|FAQ|RSS|GMT|AFP|URL|EDT)$',re.I)
BAD = re.compile(r'https?://|www\.|[<>{}]|ignore .{0,20}instructions|忽略.{0,10}指令',re.I)

def discover(base,plan,limit=3):
    actors={}
    topic=plan['topic']
    english=plan.get('variants',{}).get('en') or topic
    def add(name,role,weight,d,context):
        name=re.sub(r'^(?:The|And|Of|For|In|and|of|for) ','',name.strip())
        if re.search(r'^(Men$|Women$|Children$|Board and |No |Committee$|Association$|Company$|全国重点|Latest |Related )',name) or re.search(r'copyright|©|广告|相关链接',context,re.I):return
        if len(name)<3 or len(name)>72 or IGNORE.fullmatch(name) or BAD.search(context):return
        key=name.casefold()
        entry=actors.setdefault(key,dict(name=name,role=role,weight=weight,context=context[:180],
                                        url=d.get('read_url') or d['url'],pages=set()))
        entry['pages'].add(d['url'])
        if weight>entry['weight']:entry.update(role=role,weight=weight,context=context[:180],url=d.get('read_url') or d['url'])
    for d in base['versions']:
        if d.get('body_state')!='正文':continue
        for line in d['text'][:9000].splitlines():
            if not 24<=len(line)<=2500:continue
            for regex,role,w in [(COMPANY,'合作及研制机构',10),(ORG,'机构',7),(ATTR,'报道归因',5),(ACRONYM,'机构缩写',2)]:
                for m in regex.finditer(line):
                    add(m[1] if m.lastindex else m[0],role,w,d,line[max(0,m.start()-65):m.end()+65])
    for d in base['versions']:
        for m in re.finditer(r"\b([A-Z][\w-]+(?: [A-Z][\w-]+)?)['’]s [A-Z][a-z]+",d.get('title','')):
            add(m[1],'关联主体',6,d,d['title'])
        for m in re.finditer(r'\b[A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)?(?= (?i:announces?|approves?|unveils?|launches?|releases?|introduces?)\b)',d.get('title','')):
            add(m[0],'发布主体',6,d,d['title'])
    for d in base['versions']:
        host=(urlsplit(d['url']).hostname or '').split('.')
        for word in re.findall(r'\b[A-Z][A-Za-z]{2,}\b',d.get('title','')):
            if word.lower() in host:
                add(word,'署名网站',7,d,d['title'])
    ranked=sorted(actors.values(),key=lambda a:-(a['weight']+min(len(a['pages']),4)))
    year=(plan.get('window',{}).get('end') or '')[:4]
    results=[];short=set()
    for a in ranked:
        name=a['name']
        abbr=''.join(x[0] for x in name.split() if x[0].isupper())
        if any(x['query'].lower().startswith(english.lower()) and name.lower() in english.lower() for x in results):continue
        if any(name.casefold() in x['name'].casefold() for x in results):continue
        if name in short or (len(abbr)>1 and abbr in short):continue
        if not re.search('[一-鿿]',name) and not re.search('[a-zA-Z]',english):continue
        short.add(name)
        if len(abbr)>1:short.add(abbr)
        zh=bool(re.search('[一-鿿]',name))
        query=topic if zh else english
        terms=[name] if name.casefold() not in query.casefold() else []
        terms.extend([query,year if year not in query else '', '官方 发布' if zh else 'official statement'])
        results.append(dict(name=name,role=a['role'],url=a['url'],context=a['context'],
                            query=' '.join(filter(None,terms))[:200]))
        if len(results)>=limit:break
    return results

def search(query):
    url='https://www.bing.com/search?'+urlencode(dict(q=query,format='rss'))
    with urlopen(Request(url,headers={'User-Agent':'FactLens/1.0'}),timeout=10) as r:
        return channels.parse_feed(r.read(1000000),'Bing Web')[:8]

def retrieve(actors,sid,limit,provider=None):
    def fetch(actor):
        try:
            hits=(provider or search)(actor['query'])
            rows=[]
            for hit in hits[:12]:
                try:public_news.target(hit['url'])
                except (ValueError,KeyError):continue
                # Web RSS timestamps can be crawl times. Verify publication on the page.
                url=hit['url']
                if actor['query'].startswith('site:'):
                    zone=actor['query'].split()[0][5:]
                    host=urlsplit(url).hostname
                    if host!=zone and not host.endswith('.'+zone):continue
                rows.append(dict(url=url,title=hit.get('title',''),source='参与方补搜',
                                 actor=actor['name'],rank=len(rows),focused=actor['query'].startswith('site:')))
            state='成功' if rows else '无候选'
        except jobs.Cancelled:raise
        except Exception:rows,state=[],'渠道失败'
        channels._log(sid,'参与方补搜','全球',actor['role'],'',actor['query'],state,len(rows))
        return dict(actor,state=state,hits=len(rows)),rows
    with ThreadPoolExecutor(3) as pool:
        items=list(pool.map(fetch,actors[:max(0,limit)]))
    return [x for x,_ in items],[d for _,rows in items for d in rows]

def refine(actors,rows,plan):
    """Acronyms and domains are search hints only, never proof of authorship."""
    out=[]
    for a in actors:
        name=a['name']
        chinese=bool(re.search('[一-鿿]',name))
        topic=plan['topic'] if chinese else plan.get('variants',{}).get('en',plan['topic'])
        abbr=''.join(x[0] for x in name.split() if x[0].isupper())
        domains=[]
        for d in rows:
            if d.get('actor')!=name:continue
            host=urlsplit(d['url']).hostname or ''
            if chinese:
                parts=re.split(r'[|—_–-]',d['title'])
                match=len(parts)>1 and 3<=len(parts[-1].strip()) and parts[-1].strip() in name
            else:
                match=any(len(label)>=3 and (label.casefold()==abbr.casefold() or
                          label.casefold() in name.lower().split()) for label in host.split('.'))
            if match:domains.append(host)
        if domains:
            site='site:'+domains[0]
        elif len(abbr)>=3 and re.search(r'\b(Association|Society|Foundation|Council|Federation)\b',name):
            site='site:'+abbr.lower()+'.org'
        else:continue
        words=re.findall(r'[一-鿿]{2,}|[A-Za-z0-9-]+',topic)
        query=' '.join([site,*words[:4],plan.get('window',{}).get('end','')[:4]])
        out.append(dict(a,query=query,role='官网限定'))
    return out

def public_record(base,plan):
    """Look for the most frequently mentioned numbered entity in public records."""
    from collections import Counter
    mentions=Counter()
    examples={}
    zones=set()
    for d in base['versions']:
        if d.get('body_state')!='正文':continue
        host=urlsplit(d['url']).hostname or ''
        match=re.search(r'(?:^|\.)(gov(?:\.[a-z]{2})?)$',host)
        if match:zones.add(match[1])
        seen=set()
        for hit in re.finditer(r'(?:将|发射|发布|搭载|、|“|「)([一-鿿]{2,7}\d{2,4}[一-鿿])(?=、|和|”|」|，|及|。)',d['text']):
            name=hit[1]
            if name not in seen:
                seen.add(name);mentions[name]+=1
                examples[name]=(d['url'],d['text'][max(0,hit.start()-30):hit.end()+45])
    if not mentions or not zones:return []
    name,n=mentions.most_common(1)[0]
    if n<2:return []
    url,context=examples[name]
    return [dict(name=name,role='公共记录',url=url,context=context,query='site:'+sorted(zones)[0]+' "'+name+'" '+plan['window']['end'][:7])]

def leads(base,plan,sid,limit,provider=None):
    actors=discover(base,plan)
    if provider is None:
        import factlens.search.search_engines as search_engines
        router=search_engines.Router(plan,sid,limit,base['versions'])
        records=public_record(base,plan)
        if not actors and not records:
            actors=[dict(name=plan['topic'],query=plan['topic'],role='事件',url='',context='未提取到参与方')]
        reserve=min(2+len(records),max(0,limit-len(actors)))
        rows=router.run(actors,reserve)
        more=records+refine(actors,rows,plan)
        results=router.run(more)
        results.extend(router.run(actors))
        return router.audit,results+rows
    first,rows=retrieve(actors,sid,limit,provider)
    more=public_record(base,plan)+refine(actors,rows,plan)
    more=list({a['query']:a for a in more}.values())
    second,results=retrieve(more,sid,limit-len(first),provider)
    return first+second,results+rows

def shortlist(rows,plan,old,limit=10):
    import factlens.search.news as news
    from urllib.parse import parse_qsl,urlunsplit
    known={research.identity(dict(url=d.get('read_url') or d['url'])) for d in old if d.get('body_state')=='正文'}
    ranked=[]
    for d in rows:
        u=urlsplit(d['url'])
        params=[(k,v) for k,v in parse_qsl(u.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in ('googsrc','trk','fbclid','gclid')]
        url=urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),''))
        if re.search(r'/(?:19|20)\d\d/',u.path) and plan['window'].get('start') and plan['window']['start'][:4]==plan['window'].get('end','')[:4] and '/'+plan['window']['start'][:4]+'/' not in u.path:continue
        relevance=news.score(dict(title=d['title'],text=u.path),plan)
        retry=d.get('source')=='首轮地址重读'
        score=12*d['focused']+min(10,relevance*2)-2*d['rank']+int(retry)*10
        if not relevance and not (retry and u.path.lower().endswith('.pdf')) and (not d['focused'] or d['rank']>1):continue
        ranked.append((score,dict(d,url=url)))
    result=[];hosts={}
    for score,d in sorted(ranked,key=lambda t:-t[0]):
        k=research.identity(d);host=urlsplit(d['url']).hostname
        if k in known or hosts.get(host,0)>=3:continue
        hosts[host]=hosts.get(host,0)+1
        known.add(k);result.append(d)
        if len(result)>=limit:break
    return result

def retry_candidates(base,plan):
    """Recover likely originals from title-only hits, even if the search provider fails."""
    actors=discover(base,plan)
    rows=[]
    for d in base['versions']:
        if d.get('body_state')=='正文':continue
        url=d.get('url','')
        try:host,_=public_news.target(url)
        except ValueError:continue
        title=d.get('title','')
        name=next((a['name'] for a in actors if a['name'].lower() in host.split('.')),None)
        if not (name or re.search(r'\.gov(?:\.[a-z]{2})?$',host) or
                re.search(r'\b(?:model card|technical report|approval letter|official statement|data sheet)\b|技术报告|说明书|批复|正式公告',title,re.I)):
            continue
        rows.append(dict(url=url,title=title,source='首轮地址重读',actor=name or host,rank=len(rows),focused=False))
    return rows
