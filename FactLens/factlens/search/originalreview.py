"""Local, document-level origin candidates. Never assign a claim or independence."""
import re
from urllib.parse import urlsplit
import factlens.search.news as news
import factlens.search.origincoverage as origincoverage
import factlens.search.provenance as provenance
import factlens.search.steps as steps

INTERVIEW=re.compile(r'\b(?:told|confirmed to|spoke to|interviewed by) (?:the )?([A-Z][\w-]*(?: [A-Z][\w-]*){0,3})\b')
OFFICIAL=re.compile(r'\b(?:implementation (?:note|guidance)|press release|official statement|monitoring .{2,80} in \w+ 20\d\d|administrative order|approval letter)\b|公告|公报|批复|通知',re.I)
ACTION=re.compile(r'\b(?:voted|decided|approved|directs|recorded|issued|measured|announces|orders)\b|本局|我部|颁发|批准|许可|本委|决定',re.I)
COPY=re.compile(r'转载自|转引自|原文链接|综合报道|©.{0,60}(?:Associated Press|Reuters)|originally published (?:at|by|on)|republished from',re.I)

def labels(host):
    parts=host.lower().split('.')
    if len(parts)<2:return []
    if len(parts)>2 and parts[-2] in ('co','org','com','gov','edu','ac'):return parts[-3:-2]
    if parts[-1] in ('com','org','net','gov','edu','int','eu','io','cn'):return parts[-2:-1]
    return parts[-2:]

def direct(d,issuers,site=''):
    text=d['text'];title=d['title']
    link=d.get('read_url') or d['url']
    host=urlsplit(link).hostname or ''
    brands=[s.replace('-','') for s in labels(host) if len(s)>=3 and s not in ('www','blog','news','press')]
    if d.get('via') or COPY.search(text[:2000]) or len(text)<180:return
    header=provenance.HEADER.search(text[:750])
    gov=bool(re.search(r'\.gov(?:\.[a-z]{2})?$',host))
    # A caption's data attribution can follow an explicitly signed release.
    if header and re.search(r'(?i)^(?:date:.*\n)?this press release',text[:header.start()]):
        header=None
    if header and not (gov and re.fullmatch(r'[一-鿿]{2,16}(?:司|局|处|厅|部)',header[1])):return
    def evidence(kind,issuer,match,reason):
        pos=max(0,match.start()-85)
        return dict(version=steps.version_id(d['url'],text),kind=kind,issuer=issuer,title=title,
                    url=link,date=d.get('published',''),format=d.get('format','HTML'),parent='',
                    start=pos,quote=text[pos:pos+440],basis=reason)
    for m in INTERVIEW.finditer(text[:14000]):
        name=m[1]
        if re.sub(r'\W','',name).lower() in brands and not provenance.RELAY.search(text[max(0,m.start()-120):m.start()]):
            return evidence('媒体自采线索',name,m,'直接采访归因与站点名称一致')
    action=ACTION.search(text[:5000])
    if gov and action and (OFFICIAL.search(title) or header) and (host in issuers or header or
        any(re.search(r'\b'+re.escape(x)+r'\b',title,re.I) for x in host.split('.')[:-1] if len(x)>=3 and x!='www')):
        return evidence('机构原件候选',issuers.get(host) or (header[1] if header else host),action,'机构域名、署名或文种及履职表述')
    # Require a visible publisher marker and an original release form.
    signed=next((x for x in brands if re.search(r'\b'+re.escape(x)+r'\b',site+' '+title,re.I)),None)
    if not signed and host.startswith('blog.') and len(host.split('.'))==2:
        signed=next((x for x in brands if re.search(r'\b'+re.escape(x)+r'\b',text[:2500],re.I)),None)
    if signed:
        release=re.search(r'\b(?:we[’\x27]re (?:announcing|launching)|we (?:announce|are (?:launching|announcing))|for immediate release|this press release|model cards? (?:are|is) intended|our (?:new|latest) (?:study|report))\b',text[:2600],re.I)
        if release and not re.search(r'["“]we',text[max(0,release.start()-3):release.end()],re.I):
            return evidence('机构原件候选',site or signed,release,'站点署名及原始发布文种')
    suffix=re.search(r'[-—|_]\s*([一-鿿]{3,18})\s*$',title)
    if suffix:
        m=re.search(re.escape(suffix[1])+r'.{0,16}(?:自主研制|正式发布|自行研发|独立开发|今日宣布)',text[:1800])
        if m:return evidence('机构原件候选',suffix[1],m,'站点署名与自主研制或发布主体一致')

def review(bundle,plan):
    known=origincoverage.inventory(bundle)
    issuers={urlsplit(m['url']).hostname:m['issuer'] for m in known.values() if m['kind']=='当事方发布'}
    pages=[];found=[]
    for d in bundle['versions']:
        if d.get('body_state')=='正文' and d['version_id'] not in known and news.within(d.get('published',''),plan.get('window',{})):
            item=direct(d,issuers,d.get('site_name',''))
            if item:
                found.append(item)
                d=dict(d,retrieved=item)
        pages.append(d)
    return dict(bundle,versions=pages),found
