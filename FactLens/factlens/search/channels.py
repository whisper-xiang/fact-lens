"""News channels besides the model search plugin. Academic lookup stays in international.py."""
import json,os,urllib.parse as parse,urllib.request as request,xml.etree.ElementTree as tree
import factlens.queue.jobs as jobs
import factlens.search.steps as steps

GDELT='https://api.gdeltproject.org/api/v2/doc/doc'

def _log(search_id,channel,region,role,language,query,status,hits):
    if not search_id:return
    jobs.query('''INSERT INTO channel_log(search_id,channel,region,role,language,request,status,hits,created)
                  VALUES (?,?,?,?,?,?,?,?,?)''',
               (search_id,channel,region,role,language,str(query)[:180],status,hits,jobs.now()))

def gdelt(query,opener=None):
    params=parse.urlencode(dict(query=query,mode='ArtList',format='json',maxrecords=8,sort='datedesc'))
    req=request.Request(GDELT+'?'+params,headers={'User-Agent':'FactLens/1.0 (local research reader)'})
    open_url=opener or request.urlopen
    try:
        with open_url(req,timeout=12) as response:
            if getattr(response,'status',200)==429:return [],'限流'
            payload=json.loads(response.read().decode('utf-8','ignore') or '{}')
    except Exception as exc:
        code=getattr(exc,'code',None)
        if code==429:return [],'限流'
        return [],'超时' if 'timed out' in str(exc).lower() else '渠道失败'
    rows=[]
    for item in payload.get('articles') or []:
        rows.append(dict(title=item.get('title') or '',url=item.get('url') or '',text=item.get('title') or '',
                         published='',indexed=item.get('seendate') or '',language=item.get('language') or '',
                         channel_region=item.get('sourcecountry') or '',publisher=item.get('domain') or '',
                         source='GDELT'))
    return rows,'ok'

def parse_feed(xml,source):
    root=tree.fromstring(xml)
    ns={'a':'http://www.w3.org/2005/Atom'}
    rows=[]
    entries=root.findall('.//item') or root.findall('a:entry',ns)
    for entry in entries:
        def text(name):
            node=entry.find(name)
            if node is None:node=entry.find('a:'+name,ns)
            return (node.text or '').strip() if node is not None and node.text else ''
        link=text('link')
        if not link:
            node=entry.find('a:link',ns)
            link=node.get('href','') if node is not None else ''
        published=text('pubDate') or text('published') or text('updated')
        title=text('title')
        body=text('description') or text('summary') or text('content')
        rows.append(dict(title=title,url=link,text=body,published=published,source=source,language=''))
    return rows

def feeds():
    raw=os.getenv('FACTLENS_FEEDS','')
    if not raw:return []
    data=json.loads(raw) if raw.strip().startswith('[') else []
    return [item for item in data if isinstance(item,dict) and item.get('url')]

def gather(plan,scope,search_id,opener=None,feed_loader=None):
    """Spend the budget by region and role. Failures stay visible."""
    limit=int(scope.get('max_requests') or 12)
    quotas={'事发地':4,'国际':4,'一手':4}
    records=[];used=0
    def room(bucket):
        nonlocal used
        return used<limit and quotas[bucket]>0
    def take(bucket,count):
        nonlocal used
        quotas[bucket]-=1
        used+=count
    if os.getenv('FACTLENS_OFFLINE')=='1' and opener is None and feed_loader is None:
        for query in plan['queries'][:1]:
            if not room('国际'):break
            take('国际',1)
            _log(search_id,'GDELT','国际','新闻',','.join(plan['languages']),query,'离线未请求',0)
            records.append(steps.adapt(dict(title='',url=''),'GDELT',error='离线，未请求外部渠道'))
        return records,dict(requests=used,quotas=quotas)
    for query in plan['queries']:
        if not room('国际'):break
        found,status=gdelt(query,opener)
        take('国际',1)
        _log(search_id,'GDELT','国际','新闻',','.join(plan['languages']),query,status,len(found))
        if status!='ok':
            records.append(steps.adapt(dict(title=query,url=''),'GDELT',error=status))
            if status=='限流':break
            continue
        for item in found:
            records.append(steps.adapt(item,'GDELT'))
    for feed in feeds():
        role=feed.get('role') or '一手'
        bucket=role if role in ('事发地','国际','一手') else '一手'
        if not room(bucket):continue
        try:
            xml=(feed_loader or _load)(feed['url'])
            parsed=parse_feed(xml,feed.get('name') or feed['url'])
            status='ok'
        except Exception:
            parsed=[];status='渠道失败'
        take(bucket,1)
        _log(search_id,'RSS',bucket,feed.get('role') or '一手',feed.get('language') or '',feed['url'],status,len(parsed))
        if status!='ok':
            records.append(steps.adapt(dict(title=feed.get('name') or feed['url'],url=feed['url']),'RSS',error=status))
        for item in parsed:
            item['language']=item.get('language') or feed.get('language') or ''
            item['region']=feed.get('region') or ''
            item['region_basis']=feed.get('region_basis') or ''
            item['publisher']=feed.get('name') or ''
            entry=steps.adapt(item,'RSS')
            if entry['body_state']=='正文':entry['body_state']='摘要'
            records.append(entry)
    return records,dict(requests=used,quotas=quotas)

def _load(url):
    req=request.Request(url,headers={'User-Agent':'FactLens/1.0 (local research reader)'})
    with request.urlopen(req,timeout=12) as response:return response.read()
