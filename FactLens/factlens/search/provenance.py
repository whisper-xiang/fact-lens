"""Evidence-level attribution. No independence inferred from domain diversity."""
from difflib import SequenceMatcher
from itertools import combinations
from urllib.parse import urlsplit
import re
import factlens.search.steps as steps

HEADER=re.compile(r'(?:来源|转载自|稿源|source)\s*[:：]\s*([\u4e00-\u9fff·]{2,25}|[A-Za-z][A-Za-z .&-]{2,45})',re.I)
ATTR=re.compile(r'据?《([^》]{2,32})》(?:的)?报道|(?:according to|reported by) ([A-Z][\w.-]*(?: [A-Z][\w.-]*){0,4})')
ANON=re.compile(r'匿名|知情人士|知悉.{1,12}人士|unnamed source|anonymous|people familiar',re.I)
OBS=re.compile(r'^(?:据)?(?:本报记者|本台记者|我们)(?:在现场|现场|独立|实地|亲自)(?:观察到|看到|测得|测量|核实|验证|测试)|^we (?:independently verified|measured|observed firsthand)\b',re.I)
RELAY=re.compile(r'报道称|据称|转述|转载|援引|according to|reportedly|citing\b',re.I)
STATEMENT=re.compile(r'声明|said in a statement|in a statement|发布公告|公告称',re.I)

def attribution(c,d):
    q=c['quote']
    meta=HEADER.search(d['text'][:min(900,c['start'])])
    label=meta[1].strip() if meta else ''
    name=ATTR.search(q)
    publisher=d.get('publisher') or urlsplit(d['url']).hostname or ''
    trace=dict(publisher=publisher,byline=label,kind='来源待核',origin='',basis='',direct=False,links=[])
    if d.get('via'):
        trace.update(kind='标注转载',origin=d['via'],basis='来源链接')
    elif ANON.search(q) or ANON.search(c.get('speaker','')):
        trace.update(kind='匿名消息',basis='引文或发言人未具名')
    elif name:
        trace.update(kind='具名转述',origin=name[1] or name[2],basis=name[0])
    elif STATEMENT.search(q):
        trace.update(kind='引述声明',origin=c.get('speaker',''),basis=STATEMENT.search(q)[0])
    elif RELAY.search(q):
        trace.update(kind='媒体转述',origin=c.get('speaker',''),basis=RELAY.search(q)[0])
    elif label:
        trace.update(kind='页面署源',origin=label,basis=meta[0])
    elif publisher and OBS.search(q.strip()) and c['claim_type'] in ('事实','数据'):
        trace.update(kind='自述实测或核验',origin=publisher,basis=OBS.search(q.strip())[0],direct=True)
    return trace

def shared_text(a,b):
    x,y=a['quote'],b['quote']
    m=SequenceMatcher(None,x,y,autojunk=False).find_longest_match()
    common=x[m.a:m.a+m.size]
    if len(re.sub(r'\W','',common))>=45 and m.size>=min(len(x),len(y))*.6:return common
    return ''

def following(c,d):
    # Only a quotation immediately following the evidence can supply this clue.
    text=d['text'][c['end']:c['end']+650]
    hit=re.match(r'\s*["“「]([^"”」\n]{60,600})(?:["”」]|\n)',text)
    if not hit:return ''
    return hit[1]

def trace(bundle):
    docs={d['version_id']:d for d in bundle['versions'] if d.get('body_state')=='正文'}
    supports=bundle['supports']
    for s in supports:
        c=s['claim']
        s['trace']=attribution(c,docs[c['version_id']])
    # Hard links collapse duplicates. Similarity alone never establishes direction.
    parent={v:v for v in docs}
    def root(v):
        while parent[v]!=v:
            parent[v]=parent[parent[v]]
            v=parent[v]
        return v
    edges={}
    for a,b in combinations(supports,2):
        x,y=a['claim'],b['claim']
        i,j=x['version_id'],y['version_id']
        if i==j:continue
        left,right=docs[i],docs[j]
        p,q=a['trace'],b['trace']
        shared=shared_text(x,y)
        qa,qb=following(x,left),following(y,right)
        reverse=False
        if right.get('via') and right['via']==left['url']:
            kind,basis='标注转载',left['url']
        elif left.get('via') and left['via']==right['url']:
            kind,basis,reverse='标注转载',right['url'],True
        elif left['text']==right['text']:
            kind,basis='正文相同',x['quote'][:100]
        elif shared:
            kind,basis='疑似同稿',shared[:140]
        elif qa and qb and re.sub(r'\W','',qa).casefold()[:65]==re.sub(r'\W','',qb).casefold()[:65]:
            kind,basis='相邻引语重合',(qb if i>j else qa)[:120]
        elif (a['fact_id']==b['fact_id'] and p['origin'] and p['origin']==q['origin']
              and p['kind']==q['kind'] and p['kind'] in ('具名转述','引述声明','页面署源','标注转载')):
            kind,basis='共同署源',p['origin']
        else:continue
        if reverse or (kind!='标注转载' and i>j):i,j=j,i
        if kind in ('标注转载','正文相同'):
            parent[root(j)]=root(i)
        eid=steps.fact_id(('provenance',i,j,kind,basis))
        edges[eid]=dict(edge_id=eid,from_version=i,to_version=j,kind=kind,evidence=basis,judgment='自动',revoked=0)
        for t,other,excerpt in ((p,right,qa),(q,left,qb)):
            if kind!='标注转载' or other['version_id']==i:t['direct']=False
            link=dict(kind=kind,basis=excerpt[:120] if kind=='相邻引语重合' else basis,peer=other.get('publisher') or other['url'],url=other['url'])
            if link not in t['links']:t['links'].append(link)
    # Summarise per proposition. Never carry one article's observation to other claims.
    direct=set()
    for s in supports:
        c=s['claim']
        c['chain']=root(c['version_id'])
    for d in docs.values():d['chain']=root(d['version_id'])
    lookup={(s['fact_id'],s['support_id']):s for s in supports}
    for f in bundle['facts']:
        own=f['supports']=[lookup[(f['fact_id'],s['support_id'])] for s in f['supports']]
        reporters={s['trace']['publisher'] for s in own if s['trace']['direct']}
        direct.update(reporters)
        judgment=('有多方一手核验线索' if len(reporters)>1 else '有一手核验自述' if reporters
                  else '有同源线索' if any(s['trace']['links'] for s in own)
                  else '未能确认独立性')
        f['provenance']=dict(judgment=judgment,chains=len({s['claim']['chain'] for s in own}),documents=len({s['claim']['version_id'] for s in own}),
                             direct=len(reporters),linked=sum(bool(s['trace']['links']) for s in own),
                             unknown=sum(s['trace']['kind']=='来源待核' and not s['trace']['links'] for s in own))
        if reporters:f['status']=judgment+' · 独立性待核'
        elif any(s['trace']['links'] for s in own):f['status']='有同源线索 · 独立性待核'
    bundle['source_edges']=list(edges.values())
    bundle['stats'].update(chains=len({root(v) for v in docs}),independent=None,direct_publishers=len(direct),source_links=len(edges),
        traced=sum(s['trace']['kind']!='来源待核' or bool(s['trace']['links']) for s in supports),
        evidence_links=len(supports),passages=len({(s['claim']['version_id'],s['claim']['start'],s['claim']['end']) for s in supports}))
