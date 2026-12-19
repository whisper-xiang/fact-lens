"""Read-only, deterministic presentation of a fact snapshot."""
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
import re
import factlens.research.research as research

OUTCOME=re.compile(r'决定|通过|批准|实施|完成|成功|生效|公布|发布|启动|签订|获得|赢得|达成|上调|下调|调整|取消|暂停|恢复|终止|确认|撤销|禁止|成立|结束|approved|decided|announced|completed',re.I)
RESPONSE=re.compile(r'回应|置评|评论|否认|承认|澄清|证实|发声明|发表声明|发布声明|批评|警告|反驳|致歉|答记者问|responded|declined to comment',re.I)
UNCERTAIN=re.compile(r'预测|预计|或将|可能|有望|传闻|据称|拟于|expected|may\b|might\b',re.I)
QUANTITY=re.compile(r'\d+(?:\.\d+)?\s*(?:%|％|个?百分点|个?基点|[万亿千百]?(?:美元|元|英镑|欧元|人|件|吨|台|次|家|公里|小时|天|个|辆|例|份|户|项|枚|套)|percent|million|billion|km\b)',re.I)
ATTRIBUTED=re.compile(r'据.{0,18}(?:报道|消息|透露)|报道称|according to|reportedly',re.I)
BACKGROUND=re.compile(r'此前|原本|曾经|历史上|去年|过去|历年|背景|previously',re.I)
RISK={'冲突','口径差异','纠正','撤回','修正','争议'}
BLOCKED={'已撤回','已修正','存在争议','待核'}

def terms(text):
    return {t for t in research.tokens(text) if not t.isdigit() and t not in {'最新','消息','情况','报道','事件','news','latest','about','what'}}

def day(value):
    try:return date.fromisoformat(str(value)[:10])
    except ValueError:return None

def disagreements(bundle):
    """Return both ends of explicit relations and strictly comparable data discrepancies."""
    pairs=[];seen=set();metrics={}
    def add(a,b,label):
        key=tuple(sorted((a,b)))
        if a and b and a!=b and key not in seen:
            pairs.append(dict(ids=[a,b],reason=label));seen.add(key)
    for edge in bundle.get('fact_edges',[]):
        if edge.get('kind') in RISK and not edge.get('revoked'):
            add(edge.get('from_fact',''),edge.get('to_fact',''),edge['kind'])
    for f in bundle['facts']:
        if f.get('kind')=='观点':continue
        key=tuple(f.get(k) for k in ('subject','metric','period','unit','scope','base','place'))
        if not all(key[:4]) or not f.get('value'):continue
        for ref in metrics.setdefault(key,[]):
            try:
                if Decimal(f['value'])!=Decimal(ref['value']):add(ref['fact_id'],f['fact_id'],'同口径数值待核')
            except InvalidOperation:continue
        metrics[key].append(f)
    return pairs

def feature(f,docs,query,asof,disputed,phrases=()):
    text=f['proposition'];kind=f.get('kind','事实');fid=f['fact_id']
    supports=[]
    for s in f.get('supports',[]):
        c=s['claim'];doc=docs.get(c['version_id'])
        if doc and c.get('quote') and doc.get('text','')[c['start']:c['end']]==c['quote']:supports.append(s)
    tokens=terms(text)
    overlap=len(tokens&query)/max(len(query),1)
    score=round(40*overlap);reasons=[]
    if overlap:reasons.append('命中主题词')
    if any(p in text.casefold() for p in phrases):
        score+=5;reasons.append('完整主题短语')
    if OUTCOME.search(f.get('action','')):score+=16;reasons.append('主要动作或结果')
    elif OUTCOME.search(text):score+=7;reasons.append('包含行动或结果')
    quantity=bool(QUANTITY.search(text) or (f.get('value') and f.get('unit')))
    if quantity:score+=6;reasons.append('含数值')
    if any(m.get('high') and m['display'] in text for s in supports for m in s['claim'].get('quantities',[])):
        score+=14;reasons.append('原文区间可复核')
    # Multiple reports can be copies. Count sources only as a small, capped signal.
    chains={s['claim'].get('chain') or s['claim']['version_id'] for s in supports}
    if len(chains)>1:score+=min(9,3*(len(chains)-1));reasons.append('多篇提及，独立性待核')
    hosts=[]
    for s in supports:
        d=docs[s['claim']['version_id']]
        hosts.append(urlsplit(d.get('read_url') or d.get('url','')).hostname or '')
    traces=[s.get('trace',{}) for s in supports]
    if any(t.get('direct') for t in traces):score+=9;reasons.append('有核验自述')
    if any(re.search(r'\.gov(?:\.[a-z]{2})?$',h) and not t.get('byline') for h,t in zip(hosts,traces)):
        score+=9;reasons.append('政府网站原文')
    reply=bool(RESPONSE.search(text) or any(t.get('kind')=='引述声明' for t in traces))
    if reply:score+=3
    if any(t.get('kind')=='引述声明' for t in traces):score+=6;reasons.append('引述声明')
    anonymous=any(t.get('kind')=='匿名消息' for t in traces)
    uncertain=bool(UNCERTAIN.search(text))
    if kind=='观点' or uncertain:score-=16;reasons.append('观点或预期')
    if anonymous:score-=15;reasons.append('匿名消息')
    if f.get('background_only'):
        score-=15;reasons.append('主题关联较弱，保留在全部结果')
    if BACKGROUND.search(text):score-=10;reasons.append('背景信息')
    if not supports:score-=100;reasons.append('缺少可定位正文')
    if fid in disputed or f.get('status') in BLOCKED:score-=40;reasons.append('存在分歧或修订')
    event=day(f.get('period'))
    if not asof or not event or event>asof or uncertain:event=None
    attributed=bool(ATTRIBUTED.search(text))
    if terms(f.get('subject',''))&query:score+=5;reasons.append('主体匹配')
    if attributed and not anonymous:
        score+=9;reasons.append('保留报道归属')
    if event and (asof-event).days>30:event=None
    return dict(id=fid,score=score,reasons=reasons or ['可定位正文'],source=next((h for h in hosts if h),''),
        day=event.isoformat() if event else '',reply=reply,quantity=quantity,attributed=attributed,
        eligible=bool(supports) and not f.get('background_only') and not anonymous and not uncertain and fid not in disputed and f.get('status') not in BLOCKED,
        tokens=tokens,text=text,kind=kind,subject=f.get('subject',''),action=f.get('action',''))

def similar(a,b):
    x,y=a['tokens'],b['tokens']
    if a['reply'] and b['reply']:
        if a['action']==b['action'] and a['subject']!=b['subject']:return False
        if a['subject'] and a['subject'].casefold()==b['subject'].casefold():return True
    if a['subject'] and b['subject'] and a['subject']!=b['subject'] and a['action']!=b['action'] and not (a['quantity'] and b['quantity']):
        return len(x&y)/max(1,len(x|y))>=.65
    return bool(x and y) and (len(x&y)/min(len(x),len(y))>=.68 or
        (a['quantity'] and b['quantity'] and len(x&y)/min(len(x),len(y))>=.48))

def organize(bundle):
    docs={v['version_id']:v for v in bundle.get('versions',[]) if v.get('body_state')=='正文'}
    topic=(bundle.get('queries') or [''])[0]
    query=terms(topic)
    phrases=re.findall(r'[一-鿿]{4,}',topic.casefold())
    pairs=disagreements(bundle)
    disputed={i for p in pairs for i in p['ids']}
    rows=[feature(f,docs,query,day(bundle.get('created')),disputed,phrases) for f in bundle['facts']]
    gaps=list(dict.fromkeys((bundle.get('followup') or {}).get('after',[])+bundle.get('gaps',[])))
    if '原始公告' in gaps:
        for r in rows:
            if r['attributed'] and r['eligible'] and r['kind']=='事实':
                r['score']+=4
                r['reasons'].append('缺原始公告，优先注明出处的表述')
    # Break near ties by how much of the query the statement preserves.
    ranked=sorted(rows,key=lambda x:(-x['score'],-len(x['tokens']&query)))
    def choose(pool,limit=3):
        picked=[]
        for r in pool:
            if not any(similar(r,p) for p in picked):picked.append(r)
            if len(picked)==limit:break
        return picked
    candidates=[r for r in ranked if r['eligible']]
    core=choose([r for r in candidates if r['kind'] in ('事实','数据') and not r['reply']
                 and (not query or query&r['tokens']) and not BACKGROUND.search(r['text'])
                 and (r['kind']!='数据' or OUTCOME.search(r['action']) or not OUTCOME.search(r['text']))])
    if core:core=[r for r in core if r['score']>=core[0]['score']*.72]
    numbers=choose([r for r in candidates if r['quantity'] and (r['kind']!='观点' or r['attributed'])])
    events=choose(sorted([r for r in candidates if r['day'] and r['kind']!='观点'],
                         key=lambda x:x['day'],reverse=True))
    replies=choose([r for r in candidates if r['reply']],4)
    by_id={r['id']:r for r in rows}
    issues=[p for p in pairs if all(i in by_id for i in p['ids'])]
    if not core:gaps.append('缺少可直接展示的核心事实')
    # Keep one representative of a near-duplicate family near the top of the full list.
    front=list(core)
    for r in ranked:
        if len(front)>=5:break
        if r['eligible'] and not any(similar(r,p) for p in front):front.append(r)
    order=list(dict.fromkeys(r['id'] for r in front+ranked))
    return dict(order=order,core=[r['id'] for r in core],numbers=[r['id'] for r in numbers],
                events=[r['id'] for r in events],replies=[r['id'] for r in replies],issues=issues,gaps=gaps,
                info={i:{k:r[k] for k in ('source','reasons','day','attributed')} for i,r in by_id.items()})
