"""Retrieve institutional records and follow DOI links without treating metadata as full text."""
import concurrent.futures as futures
import json,os,re
import urllib.parse as url
import urllib.request as http
import factlens.fetch.fulltext as fulltext
import factlens.research.research as research

# Discovery hints only. Always download and verify the source before using it.
CATALOG=[
 ('粮食市场管理暂行办法','https://policy.mofcom.gov.cn/claw/clawContent.shtml?id=2804','政策原文','制度背景|统购统销|收购政策'),
 ('关于国营农牧场粮食统购统销的联合指示','https://policy.mofcom.gov.cn/claw/clawContent.shtml?id=4161','政策原文','具体机制|征购|国营农牧场'),
 ('全国各种价格总指数（上年=100）','https://www.stats.gov.cn/sj/ndsj/2001c/i0901c.htm','统计表','阶段|比价指数|价格指数'),
 ('全国各种价格总指数（1978年=100）','https://www.stats.gov.cn/sj/ndsj/2001c/i0902c.htm','统计表','阶段|测算|价格指数'),
 ('Performance and mechanisms of the Maoist economy – a holistic approach, 1950-1980','https://eprints.lse.ac.uk/124262/3/article-p646_2.pdf','英文论文','国内外|国外|反事实|国际研究')]
DOI=re.compile(r'10\.\d{4,9}/[-._;()/:a-zA-Z0-9]+',re.I)

def catalog():
    raw=os.getenv('FACTLENS_CATALOG')
    if raw is None:return list(CATALOG)
    if raw.strip() in ('','0','off'):return []
    return [tuple(item) for item in json.loads(raw)]

def locations(doi):
    path='https://api.openalex.org/works/https://doi.org/'+url.quote(doi,safe='/')+'?select=doi,locations,title'
    with http.urlopen(path,timeout=8) as response:data=json.load(response)
    if str(data.get('doi')).lower()!='https://doi.org/'+doi.lower():return []
    return list(dict.fromkeys(loc[key] for key in ('pdf_url','landing_page_url')
        for loc in data.get('locations') or [] if loc.get('is_oa') and fulltext.permitted(loc.get(key))))[:4]

def read(d):
    doi=url.unquote(url.urlsplit(d['url']).path).strip('/')
    if d.get('route')=='DOI 开放版本':
        try:d['openLinks']=locations(doi)
        except Exception:return '开放版本查询失败'
        if not d['openLinks']:return '未找到可读取的开放版本'
    fulltext.expand(d)
    return d.get('access','未读到正文')

def acquire(x,notify,checkpoint):
    if 'acquisition' in x or os.getenv('FACTLENS_OFFLINE')=='1':return
    docs=x['docs'];tasks=x['questions'];todo=[]
    if re.search('工农(?:业)?(?:产品)?(?:价格)?剪刀差|统购统销|工农业商品综合比价',x['q']):
        for title,link,route,pattern in catalog():
            matches=[i for i,t in enumerate(tasks) if re.search(pattern,t['title'])]
            if not matches:matches=[i for i,t in enumerate(tasks) if re.search(pattern,t['need'])][:2]
            if not matches:continue
            d=dict(title=title,url=link,source='机构目录',kind='标题',text='',route=route,
                   englishSearch=route=='英文论文',attempted=True)
            todo.append((d,matches))
    for i,d in enumerate(docs):
        u=url.urlsplit(d.get('url',''))
        if u.hostname not in ('doi.org','dx.doi.org') or not DOI.fullmatch(url.unquote(u.path).strip('/')):continue
        if d['kind'] in fulltext.KINDS or d.get('offTopic'):continue
        hits=[j for j,t in enumerate(tasks) if i in t.get('hits',[])]
        if not hits:continue
        todo.append((dict(d,route='DOI 开放版本',attempted=True),hits))
        if sum(doc['route']=='DOI 开放版本' for doc,_ in todo)>=6:break
    if not todo:return
    notify(f'追查原文 · {len(todo)} 项机构档案和开放版本')
    audit=[]
    with futures.ThreadPoolExecutor(5) as pool:
        for (d,targets),status in zip(todo,pool.map(read,[d for d,_ in todo])):
            ok=d['kind'] in fulltext.KINDS
            row=dict(title=d['title'],route=d['route'],url=d.get('readUrl') or d['url'],status=status,chapters=targets)
            audit.append(row)
            if not ok:continue
            index=next((i for i,old in enumerate(docs) if research.identity(old)==research.identity(d) or old.get('text')==d['text']),len(docs))
            if index==len(docs):docs.append(d)
            elif docs[index]['kind'] not in fulltext.KINDS:docs[index].update(d)
            else:docs[index].update(route=d['route'])
            row.update(index=index,chars=len(docs[index]['text']))
            for j in targets:
                hits=tasks[j].setdefault('hits',[])
                if index not in hits:hits.append(index)
    x['acquisition']=audit
    notify(f"追查原文 · 读到 {sum('index' in a for a in audit)}/{len(audit)} 项，未读到的保留原因")
    checkpoint(x)


def price_checks(rows,docs):
    """Recompute published ratios only from cited rows of the known NBS table layout."""
    from decimal import Decimal,ROUND_HALF_UP
    tables={link:('上年=100' if '0901' in link else '1978年=100')
            for _,link,route,_ in CATALOG if route=='统计表'}
    seen=set()
    for i,row in enumerate(rows):
        if row.get('verdict') not in ('保留','收窄') or row.get('part'):continue
        for j,quote in row.get('e',[]):
            if not 0<=j<len(docs):continue
            d=docs[j]
            base=tables.get(d.get('readUrl') or d.get('url'))
            if not base or base not in quote or quote not in d.get('text','').splitlines():continue
            if not re.search(r'农产品收购\s*\|\s*农村工业品\s*\|\s*工农业商品',quote) or '综合比价指数' not in quote:continue
            m=re.search(r'\b((?:19|20)\d\d)\s*\|(.+)',quote)
            if not m or m[1] not in row['body'] or (base,m[1]) in seen:continue
            parts=[v.strip() for v in m[2].split('|')]
            if len(parts)<7 or any(parts[7:]) or not all(re.fullmatch(r'\d{1,5}\.\d',v) for v in parts[4:7]):continue
            farm,industrial,published=map(Decimal,parts[4:7])
            if not farm or farm==industrial:continue
            value=(industrial/farm*100).quantize(Decimal('0.1'),rounding=ROUND_HALF_UP)
            if value!=published:continue
            seen.add((base,m[1]))
            yield dict(cells=[f'{m[1]}年工农业商品综合比价指数（{base}）',
                f'农村工业品零售价格指数 ÷ 农产品收购价格指数 × 100，{industrial} ÷ {farm} × 100 ≈ {value}，与公布值一致'],rows=[i])
