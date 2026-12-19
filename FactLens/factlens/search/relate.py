"""Source chains, attribution, disagreements, and snapshot diffs. Rules are deterministic."""
import hashlib,re
from datetime import datetime,timedelta
import factlens.research.depth as depth
import factlens.search.steps as steps

OPINION=re.compile(r'预测|预计|或将')
CORRECTION=re.compile(r'勘误|更正为|改为')
RETRACT=re.compile(r'撤回|撤销通告')
PLACES=re.compile(r'[甲乙丙丁]港')
DAY=re.compile(r'\d{4}-\d{2}-\d{2}')

def body_key(text):
    return hashlib.sha256(re.sub(r'\s+','',text or '').encode()).hexdigest()[:16]

def _sentences(text):
    cursor=0
    for piece in re.split(r'(?<=[。！？])',text or ''):
        start=cursor+len(piece)-len(piece.lstrip())
        quote=piece.strip()
        cursor+=len(piece)
        if len(quote)>=8:yield start,quote

def _day(text,published):
    found=DAY.search(text or '')
    if found:return found.group()
    base=(published or '')[:10]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',base):return ''
    if '次日' in (text or ''):
        return (datetime.fromisoformat(base)+timedelta(days=1)).date().isoformat()
    return base

def _places(text,fallback):
    found=list(dict.fromkeys(PLACES.findall(text or '')))
    if found:return found
    return [fallback] if fallback else ['']

def _speaker(text,record):
    if '目击者' in text:return '目击者','现场'
    if '记者看到' in text or '现场' in text:return '现场记者','现场'
    if '分析师' in text or OPINION.search(text):return '分析师','分析'
    if '货主' in text:return '货主','受影响方'
    if '港务局' in text or '通告' in text:return '港务局','当事方'
    role=record.get('role') or ''
    return (record.get('author') or role or '未署名'),role or '未知'

def _actions(text):
    if '部分复航' in text:return [('部分复航','小型客船' if '客船' in text else '')]
    if '全面恢复' in text or '全面复航' in text:return [('全面复航','')]
    if ('复航' in text or '离港' in text) and '限制' in text:
        return [('复航','小型客船；货船仍受限制' if '货船' in text else '')]
    found=[]
    if '货船' in text and '限制' in text:found.append(('限制','货船'))
    if '小型客船' in text and ('复航' in text or '离港' in text):found.append(('复航','小型客船'))
    elif '复航' in text or '离港' in text:found.append(('复航',''))
    if '停航' in text and '复航' not in text and '离港' not in text:found.append(('停航',''))
    return found

def _claim(record,quote,start,end,**extra):
    polarity='否定' if re.search(r'未|没有|尚无|尚未',quote) else '肯定'
    return dict(version_id=record['version_id'],url=record['url'],quote=quote,start=start,end=end,
                speaker=extra.get('speaker') or '',role=extra.get('role') or '',claim_type=extra.get('claim_type') or '事实',
                place=extra.get('place') or '',action=extra.get('action') or '',scope=extra.get('scope') or '',
                value=extra.get('value') or '',unit=extra.get('unit') or '',period=extra.get('period') or '',
                base=extra.get('base') or '',metric=extra.get('metric') or '',polarity=polarity,
                published=record.get('published') or '',language=record.get('language') or '',
                publisher=record.get('publisher') or '',chain=record.get('chain') or '')

def claims_from(record):
    text=record.get('text') or ''
    if record.get('body_state')!='正文':return []
    rows=[];spans=[]
    for start,quote in _sentences(text):
        located=steps.locate(text,quote)
        if not located:continue
        begin,end=located
        spans.append((begin,end))
        speaker,role=_speaker(quote,record)
        opinion=bool(OPINION.search(quote))
        correction=bool(CORRECTION.search(quote))
        numbers=depth.QUANTITY.findall(depth.normalized(quote))+re.findall(r'(\d+(?:\.\d+)?)(艘|架|次)',quote)
        day=_day(quote+' '+record.get('published',''),record.get('published') or '')
        bases=re.findall(r'(?:19|20)\d\d年=100|上年=100',quote)
        base=bases[0] if len(bases)==1 else ''
        metric='数量' if numbers else ''
        if '价格' in quote or '指数' in quote:metric='价格指数' if '指数' in quote else '价格'
        places=_places(quote,record.get('place') or '')
        actions=_actions(quote) or [('', '')]
        kind='观点' if opinion else ('修正' if correction else ('数据' if numbers else '事实' if any(action for action,_ in actions) else ''))
        if not kind:continue
        for place in places:
            for action,scope in actions:
                if numbers and not action:
                    for value,unit in numbers:
                        rows.append(_claim(record,quote,begin,end,speaker=speaker,role=role,claim_type=kind,place=place,
                                           value=value,unit=unit,period=day,base=base,metric=metric or '数值',scope=scope))
                elif numbers and correction:
                    for value,unit in numbers:
                        rows.append(_claim(record,quote,begin,end,speaker=speaker,role=role,claim_type='修正',place=place,
                                           action=action,value=value,unit=unit,period=day,metric=metric or '数值',scope=scope))
                else:
                    rows.append(_claim(record,quote,begin,end,speaker=speaker,role=role,claim_type=kind,place=place,
                                       action=action,scope=scope,period=day,metric=metric))
    record['unread']=steps.unread(text,spans)
    return rows

def _fact_key(claim):
    if claim.get('statement'):
        return ('atom',claim['subject'],claim['action'],claim['scope'],claim['period'],claim['claim_type'],
                claim['polarity'],claim['statement']) + ((claim['speaker'],) if claim['claim_type']=='观点' else ())
    if claim['value']:
        return ('data',claim['metric'],claim['value'],claim['unit'],claim['period'],claim['base'],claim['scope'],claim['place'],claim['polarity'])
    action=claim['action']
    if action=='离港':action='复航'
    return ('event',claim['place'],action,claim['scope'],claim['period'],claim['polarity'])

def _union(parent,a,b):
    def find(item):
        while parent[item]!=item:
            parent[item]=parent[parent[item]]
            item=parent[item]
        return item
    left,right=find(a),find(b)
    if left!=right:parent[right]=left

def analyze(records,scope=None):
    scope=scope or {}
    abroad=(scope.get('regions') or {}).get('abroad') or '中国大陆'
    incident=scope.get('incident_region') or ''
    versions=[]
    for raw in records:
        item=raw if raw.get('body_state') else steps.adapt(raw,raw.get('channel') or '材料')
        text=item.get('text') or ''
        item=dict(item,version_id=steps.version_id(item.get('url') or item.get('title') or '',text),
                  content_hash=hashlib.sha256(text.encode()).hexdigest()[:16])
        item['chain']=item['version_id']
        versions.append(item)
    parent={item['version_id']:item['version_id'] for item in versions}
    by_body={}
    for item in versions:
        if item.get('text'):by_body.setdefault(body_key(item['text']),[]).append(item['version_id'])
    by_url={}
    for item in versions:
        if item.get('url'):by_url.setdefault(item['url'],[]).append(item)
    for group in by_body.values():
        for other in group[1:]:_union(parent,group[0],other)
    for item in versions:
        if item.get('via'):
            root=next((other for other in versions if other['url']==item['via'] and other['version_id']!=item['version_id']),None)
            if root:_union(parent,root['version_id'],item['version_id'])
    by_statement={}
    for item in versions:
        statement=_statement(item.get('text') or '')
        if '声明' in statement:by_statement.setdefault(body_key(statement),[]).append(item['version_id'])
    for group in by_statement.values():
        for other in group[1:]:_union(parent,group[0],other)
    def root_of(vid):
        while parent[vid]!=vid:
            parent[vid]=parent[parent[vid]]
            vid=parent[vid]
        return vid
    for item in versions:item['chain']=root_of(item['version_id'])
    claims=[];failures=[];clues=[]
    from factlens.search import local_atoms
    raw=[v for v in versions if 'atoms' not in v and v.get('body_state')=='正文'
         and not v.get('error') and (re.search(r'\d[%％]',v['text']) or
         (not re.search('[一-鿿]',v['text']) and re.search(r'[A-Za-z]{2,} [a-z]+ ',v['text'])))]
    if raw:
        for v in raw:v['atoms']=[]
        try:
            if local_atoms.recover(raw,dict(topic=scope.get('q',''))):
                failures.append('本地原文候选，未经模型核验')
        except (ImportError,OSError):
            failures.append('未安装本地句法模型')
        for v in raw:
            if not v['atoms']:
                clues.append(dict(title=v.get('title',''),url=v.get('url',''),channel=v.get('channel','材料'),
                                  version_id=v['version_id'],reason='未提取到结构完整的原文陈述'))
    for item in versions:
        if item.get('error'):
            failures.append(_failure(item))
            clues.append(dict(title=item.get('title') or item['channel'],url=item.get('url') or '',reason=failures[-1],channel=item['channel']))
            continue
        if item.get('body_state') in ('标题','摘要'):
            clues.append(dict(title=item.get('title') or '',url=item.get('url') or '',reason=item.get('reason') or '仅有标题，尚未核验正文',channel=item['channel']))
            continue
        if item.get('body_state')!='正文':
            failures.append(_failure(item))
            continue
        if 'atoms' in item:
            for atom in item['atoms']:
                claims.append(dict(atom,version_id=item['version_id'],url=item['url'],chain=item['chain'],
                                   publisher=item.get('publisher',''),published=item.get('published',''),language=item.get('language','')))
        else:claims.extend(claims_from(item))
    facts={};supports=[]
    for claim in claims:
        if claim['claim_type']=='观点' and not claim.get('statement'):
            key=('opinion',claim['speaker'],claim['quote'][:80],claim['place'])
        else:
            key=_fact_key(claim)
        fid=steps.fact_id(key)
        fact=facts.setdefault(fid,dict(fact_id=fid,proposition=_proposition(claim),kind=claim['claim_type'] if claim.get('statement') else ('观点' if claim['claim_type']=='观点' else ('数据' if claim['value'] else '事实')),subject=claim.get('subject',''),
                                        status='单一来源',place=claim['place'],action=claim['action'],period=claim['period'],
                                        value=claim['value'],unit=claim['unit'],base=claim['base'],metric=claim['metric'],scope=claim['scope'],
                                        polarity=claim['polarity'],published=claim['published'],supports=[]))
        if claim.get('statement'):
            claim['config']='atom-'+steps.fact_id(key)
        support_id=steps.claim_id(claim['version_id'],claim['start'],claim['end'],claim.get('config',steps.EXTRACT))
        if any(item['support_id']==support_id for item in fact['supports']):continue
        support=dict(support_id=support_id,fact_id=fid,claim=claim,role=claim['role'] or '未知')
        fact['supports'].append(support)
        supports.append(support)

    source_edges=_source_edges(versions,parent)
    fact_edges=_fact_edges(list(facts.values()))
    _mark_status(facts,fact_edges,source_edges)
    publishers=[]
    seen=set()
    classes=[]
    for item in versions:
        name=item.get('publisher') or ''
        if not name or name in seen:continue
        seen.add(name)
        kind=_region_class(item,abroad)
        publishers.append(dict(name=name,region=item.get('region') or '',basis=item.get('region_basis') or '',kind=kind,language=item.get('language') or ''))
        classes.append(kind)
    statements={body_key(claim['quote']) for claim in claims if '声明' in claim['quote'] or claim['speaker']=='港务局'}
    roles=sorted({support['claim']['role'] for support in supports if support['claim']['role'] and support['claim']['role']!='未知'})
    gaps=[]
    if not any('atoms' in v for v in versions) and any(item.get('place','').endswith('港') or '港' in (item.get('text') or '') for item in versions):
        if '受影响方' not in roles and '货主' not in roles:gaps.append('受影响方视角缺少公开陈述')
    expect=scope.get('expect_roles') or []
    for role in expect:
        if role not in roles:gaps.append(role+'视角缺少公开陈述')
    languages={}
    for item in versions:
        if item.get('language'):languages[item['language']]=languages.get(item['language'],0)+1
    stats=dict(publishers=len(publishers),foreign=sum(item['kind']=='境外' for item in publishers),
               local=sum(bool(incident) and item['kind']!='未知' and item['region']==incident for item in publishers),
               unknown_region=sum(item['kind']=='未知' for item in publishers),languages=languages,
               chains=len({item['chain'] for item in versions if item.get('text')}),
               independent=_independent(versions,source_edges),statements=len(statements) or len({item['chain'] for item in versions if item.get('text') and not item.get('via') and item.get('body_state')=='正文'}),
               readable=sum(item.get('body_state')=='正文' for item in versions),documents=len(versions),
               roles=roles)
    events=_events(facts)
    return dict(versions=versions,claims=claims,facts=list(facts.values()),supports=supports,source_edges=source_edges,
                fact_edges=fact_edges,events=events,clues=clues,failures=failures,gaps=gaps,stats=stats,
                publishers=publishers,scope_hash=_scope_hash(scope))

def _failure(item):
    err=item.get('error') or '未返回'
    if err in ('限流','超时','渠道失败','离线，未请求外部渠道'):
        return f"{item.get('channel') or '渠道'}{err}，不能据此判断没有境外报道"
    if '删除' in err:return '页面不可读，不作为撤回'
    return err

def _proposition(claim):
    if claim.get('statement'):return claim['statement']
    if claim['claim_type']=='观点':return claim['speaker']+'：'+claim['quote'][:40]
    if claim['value']:return ' '.join(part for part in (claim['place'],claim['period'],claim['base'],claim['metric'],claim['value']+claim['unit'],claim['scope']) if part)
    return ' '.join(part for part in (claim['place'],claim['period'],claim['scope'],claim['action']) if part)

def _source_edges(versions,parent):
    edges=[];seen=set()
    by_id={item['version_id']:item for item in versions}
    for item in versions:
        root=item['chain']
        if root==item['version_id']:continue
        kind='转载'
        other=by_id.get(root)
        if other and item.get('text') and other.get('text') and body_key(item['text'])!=body_key(other['text']) and '声明' in item['text'] and '声明' in other['text']:
            if body_key(_statement(item['text']))==body_key(_statement(other['text'])):kind='共同引用'
        if item.get('role')=='现场' and not item.get('via'):kind='独立观察'
        key=(root,item['version_id'],kind)
        if key in seen:continue
        seen.add(key)
        edges.append(dict(edge_id=steps.fact_id(('edge',)+key),from_version=root,to_version=item['version_id'],kind=kind,judgment='自动',revoked=0))
    for item in versions:
        if item.get('role')=='现场' and item['chain']==item['version_id']:
            edges.append(dict(edge_id=steps.fact_id(('obs',item['version_id'])),from_version=item['version_id'],to_version=item['version_id'],kind='独立观察',judgment='自动',revoked=0))
    return edges

def _statement(text):
    match=re.search(r'声明[:：][^。]{4,80}',text or '')
    return match.group() if match else text or ''

def _fact_edges(facts):
    edges=[]
    for left in facts:
        for right in facts:
            if left['fact_id']>=right['fact_id']:continue
            kind=''
            if left.get('subject') or right.get('subject'):
                # No automatic numeric conflict without an explicit shared definition.
                continue
            if left['unit']!=right['unit'] or left['place']!=right['place']:continue
            same_metric=left['value'] and right['value'] and left.get('value') and left['metric']==right['metric']
            corrected=any(item['claim']['claim_type']=='修正' for item in left['supports']+right['supports'])
            if same_metric and left['base'] and right['base'] and left['base']!=right['base']:kind='口径差异'
            elif same_metric and left['value']!=right['value'] and corrected:kind='纠正'
            elif same_metric and left['value']!=right['value'] and left['period'] and left['period']==right['period'] and not (left['base'] or right['base']):kind='冲突'
            if left['place'] and left['place']==right['place'] and left['action'] and right['action'] and left['action']!=right['action']:
                if '复航' in left['action']+right['action'] or '停航' in left['action']+right['action']:kind=kind or '状态变化'
            if not kind:continue
            edges.append(dict(edge_id=steps.fact_id(('fe',left['fact_id'],right['fact_id'],kind)),from_fact=left['fact_id'],to_fact=right['fact_id'],kind=kind,basis=kind,since=right['period'] or left['period']))
    return edges

def _mark_status(facts,fact_edges,source_edges):
    linked={}
    for edge in fact_edges:
        linked.setdefault(edge['from_fact'],set()).add(edge['kind'])
        linked.setdefault(edge['to_fact'],set()).add(edge['kind'])
    for fact in (facts.values() if isinstance(facts,dict) else facts):
        kinds=linked.get(fact['fact_id'],set())
        chains={item['claim'].get('chain') or item['claim']['version_id'] for item in fact['supports']}
        if '撤回' in kinds:fact['status']='已撤回'
        elif '纠正' in kinds:fact['status']='已修正'
        elif '冲突' in kinds:fact['status']='存在争议'
        elif fact.get('subject'):fact['status']='多篇提及 · 独立性待核' if len(chains)>1 else '原文已定位'
        elif len(chains)>1:fact['status']='多组独立证据'
        else:fact['status']='单一来源'

def _region_class(item,abroad):
    if not item.get('region_basis') or not item.get('region') or item['region'] in ('未知','不明',''):return '未知'
    if item['region']==abroad:return '境内'
    return '境外'

def _independent(versions,edges):
    banned={edge['to_version'] for edge in edges if edge['kind'] in ('转载','共同引用') and not edge['revoked']}
    roots=set()
    for item in versions:
        if item['version_id'] in banned:continue
        if item.get('body_state')=='正文' and item['chain']==item['version_id']:roots.add(item['chain'])
    observed={edge['from_version'] for edge in edges if edge['kind']=='独立观察' and not edge['revoked']}
    return len(roots | {item['chain'] for item in versions if item['version_id'] in observed})

def _events(facts):
    groups={}
    for fact in (facts.values() if isinstance(facts,dict) else facts):
        if fact['kind']=='观点' or not fact.get('place'):continue
        key=(fact['place'],fact.get('period') or '',fact.get('action') or fact.get('metric') or '')
        groups.setdefault(key,[]).append(fact['fact_id'])
    return [dict(event_id=steps.fact_id(('event',)+key),place=key[0],period=key[1],action=key[2],fact_ids=ids) for key,ids in groups.items()]

def _scope_hash(scope):
    import json
    kept={key:scope.get(key) for key in ('q','window','languages','regions','places','incident_region')}
    return hashlib.sha256(json.dumps(kept,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()

def changes(old,new):
    if not old or not new:return dict(comparable=False,reason='缺少可比较的快照')
    if old.get('scope_hash')!=new.get('scope_hash'):
        return dict(comparable=False,reason='检索范围已变化，不能直接比较')
    old_facts={item['fact_id']:item for item in old.get('facts') or []}
    new_facts={item['fact_id']:item for item in new.get('facts') or []}
    old_support={item['support_id'] for item in old.get('supports') or []}
    added=[];historical=[]
    watermark=old.get('created') or ''
    for fid,fact in new_facts.items():
        if fid in old_facts:continue
        published=fact.get('published') or ''
        if published and watermark and published<watermark:historical.append(fid)
        else:added.append(fid)
    added_evidence=[item['support_id'] for item in new.get('supports') or [] if item['support_id'] not in old_support and item['fact_id'] in old_facts]
    old_edges={edge['edge_id']:edge for edge in old.get('fact_edges') or []}
    corrections=[];status=[];retractions=[]
    for edge in new.get('fact_edges') or []:
        if edge['edge_id'] in old_edges:continue
        if edge['kind']=='纠正':corrections.append(edge['edge_id'])
        elif edge['kind']=='状态变化':status.append(edge['edge_id'])
        elif edge['kind']=='撤回':retractions.append(edge['edge_id'])
    reprints=[edge['edge_id'] for edge in new.get('source_edges') or [] if edge['kind']=='转载' and edge['edge_id'] not in {item['edge_id'] for item in old.get('source_edges') or []}]
    return dict(comparable=True,added_facts=added,historical=historical,added_evidence=added_evidence,
                corrections=corrections,status_changes=status,reprints=reprints,retractions=retractions)

def revise_edge(bundle,edge_id,kind):
    """Human judgment can replace an automatic link and can be revoked."""
    for edge in bundle.get('source_edges') or []:
        if edge['edge_id']!=edge_id:continue
        if edge.get('judgment')=='人工' and edge.get('previous'):
            edge['kind']=edge['previous'];edge['judgment']='自动';edge['revoked']=1;edge.pop('previous',None)
            return edge
        edge['previous']=edge['kind'];edge['kind']=kind;edge['judgment']='人工';edge['revoked']=0
        return edge
    return None
