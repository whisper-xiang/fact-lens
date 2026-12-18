"""Reusable retrieval, numeric checks, and quote location. No chapter writing."""
import hashlib,re
from datetime import datetime,timedelta,timezone
import factlens.research.depth as depth
import factlens.research.research as research

EXTRACT='factlens-extract-1'

def cache_key(version_id,config=EXTRACT):
    return hashlib.sha256(f'{version_id}\n{config}'.encode()).hexdigest()[:32]

def version_id(url,text):
    return hashlib.sha256(f'v\n{url}\n{text}'.encode()).hexdigest()[:32]

def claim_id(version_id,start,end,config=EXTRACT):
    return hashlib.sha256(f'c\n{version_id}\n{start}\n{end}\n{config}'.encode()).hexdigest()[:32]

def fact_id(key):
    return hashlib.sha256(('f\n'+'\n'.join(str(part) for part in key)).encode()).hexdigest()[:32]

def locate(text,quote):
    """Character offsets into the stored text. A miss stays unlocated."""
    if not text or not quote:return None
    start=text.find(quote)
    if start<0:return None
    return start,start+len(quote)

def unread(text,spans):
    spans=sorted((a,b) for a,b in spans if b>a)
    gaps=[];cursor=0
    for start,end in spans:
        if start>cursor and text[cursor:start].strip():gaps.append((cursor,start))
        cursor=max(cursor,end)
    if cursor<len(text) and text[cursor:].strip():gaps.append((cursor,len(text)))
    return gaps

def check_numbers(text,quotes):
    return dict(missing=research.numeric_flags(text,quotes),checks=depth.validate(text,quotes))

def parse_time(raw):
    """Keep the original string. A date-only value is not treated as local midnight."""
    raw=(raw or '').strip()
    if not raw:return dict(raw='',precision='unknown',tz=None,norm='')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',raw):
        return dict(raw=raw,precision='day',tz=None,norm=raw)
    match=re.fullmatch(r'(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2})?)(Z|[+-]\d{2}:?\d{2})?',raw)
    if not match:return dict(raw=raw,precision='raw',tz=None,norm='')
    tz=match.group(3) or None
    clock=match.group(2) if len(match.group(2))==8 else match.group(2)+':00'
    norm=''
    if tz:
        sign=1
        zone=tz
        if zone=='Z':offset=timedelta(0)
        else:
            if zone[0]=='-':sign=-1
            zone=zone[1:].replace(':','')
            offset=timedelta(hours=int(zone[:2]),minutes=int(zone[2:4]))*sign
        local=datetime.fromisoformat(match.group(1)+'T'+clock).replace(tzinfo=timezone(offset))
        norm=local.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return dict(raw=raw,precision='minute',tz=tz,norm=norm)

def adapt(item,channel,error=''):
    """One shape for every channel: source, time, and an explicit error."""
    item=item or {}
    published=str(item.get('published') or item.get('publish_time') or item.get('date') or '')
    text=str(item.get('text') or item.get('body') or '')
    title=str(item.get('title') or '')
    err=str(error or item.get('error') or '')
    if err:state='失败'
    elif text.strip() and text.strip()!=title.strip() and len(text.strip())>=8:state='正文'
    elif title or text.strip():state='标题'
    else:state='失败'
    when=parse_time(published)
    return dict(channel=channel,title=title[:200],url=str(item.get('url') or ''),text=text,
                published=published,published_raw=when['raw'] or published,published_tz=when['tz'] or '',
                precision=when['precision'],updated=str(item.get('updated') or ''),language=str(item.get('language') or ''),
                publisher=str(item.get('publisher') or ''),region=str(item.get('region') or ''),
                region_basis=str(item.get('region_basis') or ''),role=str(item.get('role') or ''),
                place=str(item.get('place') or ''),via=str(item.get('via') or ''),error=err,body_state=state,
                author=str(item.get('author') or ''))

def plan(scope):
    topic=(scope.get('q') or '').strip()[:200]
    window=scope.get('window') if isinstance(scope.get('window'),dict) else {}
    languages=[str(item)[:12] for item in (scope.get('languages') or ['zh'])][:6]
    queries=[topic]
    if window.get('start') or window.get('end'):
        queries.append(' '.join(part for part in (topic,window.get('start') or '',window.get('end') or '') if part))
    for place in scope.get('places') or []:
        if place and place not in topic:queries.append(f'{topic} {place}')
    return dict(topic=topic,queries=list(dict.fromkeys(queries))[:12],window=window,languages=languages,
                timezone=str(window.get('timezone') or ''),places=list(scope.get('places') or [])[:8])
