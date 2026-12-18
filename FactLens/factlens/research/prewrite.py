"""Build chapter reading notes from current source versions before any prose is drafted."""
import concurrent.futures as futures
import factlens.model.ark as ark
import factlens.research.comparisons as comparisons
import factlens.research.depth as depth
import factlens.fetch.fulltext as fulltext
import factlens.research.international as international
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.research.research as research
import factlens.research.studies as studies


def documents(x):
    rows=[]
    for i,d in enumerate(x['docs']):
        if d.get('offTopic') or d['kind'] not in fulltext.KINDS or d.get('source')=='手动导入':continue
        digest=library._id('body',d['text'])
        vid=library._id('ver',library._id('doc',research.identity(d)),digest)
        rows.append(dict(n=i+1,title=d['title'],url=d.get('url',''),kind=d['kind'],size=len(d['text']),
                         digest=digest,vid=vid,cited=1+sum(i in t.get('hits',[]) for t in x['questions'])))
    docs=studies.group_rows(rows)
    for d in docs:
        d['spans']=[dict(pid=library._id('p',d['vid'],a,a+len(s)),start=a,end=a+len(s),text=s,page=p,cited=False)
                    for a,s,p in research.parts(x['docs'][d['n']-1]['text'])]
    return studies.read_cards(docs)


def read(x,docs,notify,checkpoint):
    cards=x.setdefault('preCards',{})
    state=x.setdefault('reading',dict(attempted=[],notes=[]))
    todo=[d for d in docs if 'card' not in d][:2*studies.BATCH]
    for offset in range(0,len(todo),studies.BATCH):
        batch=[d for d in todo[offset:offset+studies.BATCH] if d['vid'] not in state['attempted']]
        if not batch:continue
        notify(f"写前研读 · 核对 {len(batch)} 份文献的方法和结论")
        pieces={d['n']:studies.select_excerpts(d['spans']) for d in batch}
        material=[dict(doc=d['n'],title=d['title'],passages={i+1:r['text'] for i,r in enumerate(pieces[d['n']])}) for d in batch]
        try:
            raw=ark.model(studies.PROMPT,material,4400)
            for c in raw['cards']:
                if not isinstance(c,dict) or type(c.get('doc'))!=int or c['doc'] not in pieces:continue
                result=studies.validate(c,pieces[c['doc']])
                if result:cards[next(d['vid'] for d in batch if d['n']==c['doc'])]=result
        except jobs.Cancelled:raise
        except Exception:state['notes'].append('部分研读未完成，保留原文。')
        state['attempted'].extend(d['vid'] for d in batch)
        checkpoint(x)
    for d in docs:
        if d['vid'] not in cards:continue
        card=cards[d['vid']]
        spans={r['pid']:r for r in d['spans']}
        d['card']=dict(card,items=[dict(v,id=f"{d['n']}.{i}",refs=[spans[p] for p in v['pids']])
                                   for i,v in enumerate(card['items']) if all(p in spans for p in v['pids'])])
    return state


def contrasts(docs,state,notify):
    pool=comparisons.inputs([d for d in docs if d.get('card')][:12])
    links=[]
    if len({v['doc'] for v in pool.values()})>=2:
        notify('写前对照 · 核对方法、分歧与转引')
        try:
            raw=ark.model(comparisons.PROMPT,list(pool.values()),3900)
            links,rejected=comparisons.check(raw,pool)
            if rejected:state['notes'].append(f'已剔除 {sum(rejected.values())} 组未通过校验的比较。')
        except jobs.Cancelled:raise
        except Exception:state['notes'].append('跨文献对照失败，仅保留原文数据对照。')
    items={v['id']:v for d in docs for v in d.get('card',{}).get('items',[])}
    results=[]
    for link in comparisons.display_links(links):
        ids=[f"{pool[k]['doc']}.{r['start']}" for k in (link['a'],link['b']) for r in items[k]['refs']]
        results.append(dict(kind=link['type'],reason=link['text'],sides=[link.get('left',''),link.get('right','')],ids=ids))
    for row in comparisons.scan(docs):
        sides=[row['a'],row['b']]
        same=row['sameDocument'] or row['sameWork']
        ref=next((s['reference']['work'] for s in sides if s['reference'] and s['reference']['work']),'')
        results.append(dict(kind='同源测算' if same else '数值对照',work=ref,
            reason=row['metric']+'（'+row['unit']+'）核对基准和假设。'+('不能作为独立验证。' if same else '需核实独立性。'),
            ids=[f"{s['doc']}.{s['span']['start']}" for s in sides],values=row['values'][:3]))
    return results


def plan(x,docs,results):
    chapters=[];requests=[]
    spans={f"{d['n']}.{r['start']}":r['text'] for d in docs for r in d['spans']}
    # Assign each comparison once. Shared topic words alone do not establish relevance.
    focus=research.tokens(x['q'])
    candidates=[]
    assigned=[[] for _ in x['questions']]
    for j,r in enumerate(results):
        if not all(k in spans for k in r['ids']):continue
        claim=research.tokens(' '.join([r['reason'],*r.get('sides',[])]))-focus
        words=research.tokens(' '.join(spans[k] for k in r['ids']))-focus
        for i,t in enumerate(x['questions']):
            title=research.tokens(t['title']+' '+t['question'])-focus
            target=title | (research.tokens(' '.join([t['need'],*t['terms']]))-focus)
            overlap=len(target & words)
            if overlap<2 and not title & claim:continue
            score=4*len(title & claim)+2*len(target & claim)+len(title & words)+overlap
            if r.get('values') and t.get('compare'):score+=12
            if any(int(k.split('.')[0])-1 in t.get('hits',[]) for k in r['ids']):score+=3
            candidates.append((-score,j,i))
    used=set()
    for _,j,i in sorted(candidates):
        if j in used or len(assigned[i])>=2:continue
        used.add(j)
        assigned[i].append(results[j])
    for i,t in enumerate(x['questions']):
        hits=set(t.get('hits',[]))
        direct=[d for d in docs if any(n-1 in hits for n in [d['n'],*d['aliases']])]
        chosen=assigned[i]
        gaps=[]
        def gap(priority,reason,query,engine='搜狗'):
            gaps.append(reason)
            if query:requests.append((priority,i,engine,query[:150]))
        for r in chosen:
            if r['kind']=='同源测算' and t.get('compare'):
                gap(0,'同源测算需要追查原始表格和方法说明',(r['work'] or t['query'])+' 原始数据 测算方法')
                break
        if any(r['kind']=='分歧待核' for r in chosen):
            gap(1,'分歧双方的对象、时期和定义待核对',t['query']+' 原始记录 争议')
        if t.get('global') and not any(x['docs'][d['n']-1].get('englishSearch') for d in direct):
            gap(2,'本章检索未命中英文检索渠道的正文',t.get('english','')+' empirical evidence' if t.get('english') else '','OpenAlex')
        if len(direct)<2:gap(3,'本章直接命中的去重正文不足两份',t['query']+' 原始资料 全文')
        chapters.append(dict(title=t['title'],direct=len(direct),comparisons=chosen,gaps=gaps))
    searches=[];seen=set(x.get('queries',[]))
    for _,i,engine,q in sorted(requests):
        if q in seen:continue
        searches.append(dict(chapter=i,query=q,engine=engine))
        seen.add(q)
        if len(searches)==2:break
    sources={d['n']:d['title'] for d in docs}
    excerpts={k:dict(title=sources[int(k.split('.')[0])],quote=spans[k])
              for chapter in chapters for r in chapter['comparisons'] for k in r['ids']}
    return dict(chapters=chapters,searches=searches,excerpts=excerpts)


def supplement(x,request):
    q=request['query'];t=x['questions'][request['chapter']]
    english=request['engine']=='OpenAlex'
    found=international.fetch(q,'OpenAlex') if english else ark.sogou(q)
    docs=x['docs'];seen={research.identity(d) for d in docs}
    target=research.tokens(t.get('english','') if english else x['q']+' '+t['query'])
    added=[]
    attempts=0
    for d in found:
        if not d.get('title') or not d.get('url') or research.identity(d) in seen:continue
        if not target & research.tokens(d['title']+' '+d.get('text','')):continue
        if d['kind'] not in fulltext.KINDS and fulltext.links(d) and attempts<2:
            attempts+=1
            fulltext.expand(d)
        if d['kind'] not in fulltext.KINDS:continue
        if len(target & research.tokens(d['title']+' '+d['text']))<min(2,len(target)):continue
        if any(d['text']==old.get('text') for old in docs):continue
        if english:d['englishSearch']=True
        seen.add(research.identity(d))
        added.append(d)
        break
    for d in added:
        t.setdefault('hits',[]).append(len(docs))
        docs.append(d)
    return len(added)


def prepare(x,todo,notify,checkpoint):
    if 'prewrite' not in x:
        docs=documents(x)
        state=read(x,docs,notify,checkpoint)
        results=contrasts(docs,state,notify)
        x['prewrite']=dict(plan(x,docs,results),documents=len(docs),cards=sum('card' in d for d in docs),
                           comparisons=len(results),notes=state['notes'])
        checkpoint(x)
    audit=x['prewrite']
    for request in audit['searches']:
        if 'status' in request:continue
        if x.get('allowSupplement') is False:
            request.update(status='已关闭补检',added=0)
            continue
        notify('证据补检 · '+request['query'])
        x.setdefault('queries',[]).append(request['query'])
        try:
            count=supplement(x,request)
            request.update(status='新增正文' if count else '未取得新正文',added=count)
            if count:x.setdefault('supplements',[]).append(dict(query=request['query'],reason=request['query'],added=count))
        except jobs.Cancelled:raise
        except Exception:request.update(status='检索失败',added=0)
        checkpoint(x)
    facts=x.setdefault('preFacts',{})
    pending=[i for i in todo if str(i) not in facts]
    for offset in range(0,len(pending),3):
        notify(f'写前核对 · 提取原子事实 {offset+1}–{min(offset+3,len(pending))}/{len(pending)}')
        with futures.ThreadPoolExecutor(3) as pool:
            for section in pool.map(lambda i:research.collect_facts(x,i),pending[offset:offset+3]):
                section['facts']=depth.combine(section.get('facts',[]))
                facts[str(section['index'])]=section
                checkpoint(x)
    audit['facts']=len(depth.combine(f for s in facts.values() for f in s.get('facts',[])))
    return facts
