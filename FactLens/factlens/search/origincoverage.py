"""Snapshot-level original document inventory and claim-level coverage."""
from collections import Counter,defaultdict
from itertools import combinations
import re
import factlens.search.provenance as provenance

ANONYMOUS=re.compile(r'\bsources? (?:told|confirmed|said|briefed|familiar)|\banonymous\b|匿名|知情人士|消息人士',re.I)

def inventory(bundle):
    docs={d['version_id']:d for d in bundle.get('versions',[]) if d.get('body_state')=='正文'}
    origins=bundle.get('origins') or {}
    items={}
    candidates=[d['retrieved'] for d in docs.values() if d.get('retrieved')]
    for m in candidates+origins.get('matches',[]):
        d=docs.get(m['version'])
        if not d or not m.get('quote') or not m.get('issuer'):continue
        pos=m['start']
        if pos<0 or d['text'][pos:pos+len(m['quote'])]!=m['quote']:continue
        items.setdefault(m['version'],m)
    return items

def measure(bundle):
    items=inventory(bundle)
    facts={f['fact_id'] for f in bundle.get('facts',[]) if f['kind'] in ('事实','数据')}
    witnesses=defaultdict(set)
    direct=defaultdict(list)
    matches={(m['fact'],m['version'],m.get('start'),m.get('quote')) for m in (bundle.get('origins') or {}).get('matches',[])}
    docs={d['version_id']:d for d in bundle['versions']}
    for s in bundle.get('supports',[]):
        c=s['claim'];fid=s['fact_id'];vid=c['version_id']
        if fid not in facts or vid not in items:continue
        if (fid,vid,c['start'],c['quote']) not in matches:continue
        if not c['quote'] or docs[vid]['text'][c['start']:c['end']]!=c['quote']:continue
        witnesses[fid].add(vid)
        t=s.get('trace') or {}
        if (t.get('direct') and not t.get('links') and not t.get('origin') and not docs[vid].get('via')
                and not ANONYMOUS.search(c['quote']) and not provenance.ANON.search(c['quote'])):
            direct[fid].append(vid)
    # Shared upstream evidence, including indirect links, blocks a positive pair.
    parent={}
    def root(v):
        while v in parent:
            parent[v]=parent.get(parent[v],parent[v])
            v=parent[v]
        return v
    for edge in bundle.get('source_edges',[]):
        if edge.get('revoked'):continue
        a,b=root(edge['from_version']),root(edge['to_version'])
        if a!=b:parent[a]=b
    pairs=[]
    for fid,versions in direct.items():
        for a,b in combinations(sorted(set(versions)),2):
            if root(a)==root(b):continue
            if items[a]['issuer'].casefold()==items[b]['issuer'].casefold():continue
            if docs[a].get('chain',a)==docs[b].get('chain',b):continue
            pairs.append(dict(fact=fid,versions=[a,b]))
    return dict(documents=len(items),publishers=len({i['issuer'].casefold() for i in items.values()}),
                total=len(facts),covered=len(witnesses),covered_ids=sorted(witnesses),
                missing=sorted(facts-set(witnesses)),pairs=pairs)

def compare(base,out):
    old=inventory(base);now=inventory(out)
    previous={d['version_id'] for d in base['versions'] if d.get('body_state')=='正文'}
    publishers={m['issuer'].casefold() for m in old.values()}
    before,after=measure(base),measure(out)
    additions=[]
    for vid,m in now.items():
        if vid in previous:continue
        if ANONYMOUS.search(m['quote']) or provenance.ANON.search(m['quote']):reason='匿名消息，无法排除共同上游'
        elif m['issuer'].casefold() in publishers:reason='已有发布方，未证明独立采集'
        elif any(vid in p['versions'] for p in after['pairs']):reason='有多方自述直接核验，仍需复核'
        else:reason='缺少同一主张的独立采集证据'
        additions.append(dict(version=vid,issuer=m['issuer'],reason=reason,depth=m.get('depth')))
    counts=Counter(a['depth'] for a in out['origins']['acquisition']['attempts'])
    return dict(before=before,after=after,added=additions,
                new_publishers=len({a['issuer'].casefold() for a in additions}-publishers),
                new_pairs=sum(any(v not in previous for v in p['versions']) for p in after['pairs']),
                hops=[counts[i] for i in range(1,4)])
