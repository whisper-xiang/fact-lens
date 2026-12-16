"""English-language retrieval. Search language is not author nationality."""
import urllib.request as u,urllib.parse as p,re,json,html

def terms(plan):
    return list(dict.fromkeys(s.strip()[:130] for s in plan.get('english',[]) if isinstance(s,str)
        and len(re.findall('[A-Za-z]{2,}',s))>=2 and not re.search('[一-鿿]',s)))[:2]

def fetch(q,provider):
    if provider=='OpenAlex':
        url='https://api.openalex.org/works?'+p.urlencode(dict(search=q,filter='language:en,has_abstract:true',per_page=6,select='title,doi,id,abstract_inverted_index,publication_date,primary_location,best_oa_location'))
    else:
        url='https://api.crossref.org/works?'+p.urlencode({'query.bibliographic':q,'filter':'has-abstract:true','rows':6,'select':'title,URL,abstract,publisher,container-title,issued'})
    with u.urlopen(url,timeout=12) as r:data=json.load(r)
    docs=[]
    for x in (data['results'] if provider=='OpenAlex' else data['message']['items']):
        links=[]
        if provider=='OpenAlex':
            locations=[x.get('best_oa_location') or {},x.get('primary_location') or {}]
            links=[loc[k] for k in ('pdf_url','landing_page_url') for loc in locations if loc.get(k) and loc.get('is_oa')]
            title=x.get('title');link=x.get('doi') or x['id']
            body=' '.join(w for i,w in sorted((i,w) for w,idx in (x.get('abstract_inverted_index') or {}).items() for i in idx))
            venue=((x.get('primary_location') or {}).get('source') or {}).get('display_name')
            date=x.get('publication_date')
        else:
            title=(x.get('title') or [''])[0];link=x.get('URL')
            body=html.unescape(re.sub('<[^>]+>',' ',x.get('abstract') or ''))
            venue=(x.get('container-title') or [x.get('publisher')])[0]
            date='-'.join(map(str,(x.get('issued',{}).get('date-parts') or [[]])[0]))
        if not title or not link or len(re.findall('[a-zA-Z]{3,}',body))<20:continue
        keywords=set(re.findall('[a-z]{4,}',q.lower()))-{'from','with','research','study'}
        matched=sum(w in (title+' '+body).lower() for w in keywords)
        if matched<min(len(keywords),max(2,round(.65*len(keywords)))):continue
        if not any(w in title.lower() for w in keywords):continue
        docs.append(dict(title=title,url=link,text=body.strip(),date=date or '',kind='英文摘要',source=provider,
                         venue=venue or '',englishSearch=True,openLinks=links,score=(matched+sum(w in title.lower() for w in keywords))/max(1,len(keywords))))
    return docs
