"""Extractive fallback for public news. Quotes remain in the original language."""
from datetime import date
from functools import lru_cache
import re
from threading import RLock

from factlens.search import reading
from factlens.research import research

_LOCK = RLock()
NOISE = re.compile(r'\bare intended to provide\b|Page \d+ of \d+|\.gov website|on behalf of|Highlights(?=[A-Z])|highlighted in|\(@|\||https?://|©|\b(?:cookie|subscribe|advertisement|copyright|sign up|click here|read more|share this|share .*on social media|photo credit|privacy policy|skip to|download|log in)\b|相关阅读|点击查看|版权所有|责任编辑|【返回|[{}]',re.I)
HEDGE = re.compile(r'\b(?:could|might|may(?! +\d)|would|should|will|expects?|expected|likely|predicts?|estimates?|projects?|projected|next year|forecast|believe|sets a new bar|statement of intent|plans? to)\b|预计|计划|预测|认为|或将|可能|有望',re.I)
DENIAL = re.compile(r"\b(?:never|not|no longer|denied|without)\b|n[’']t|未能|没有|否认|不再|尚未|并未",re.I)
BLANK = re.compile(r'^(?:数量|数值|数据|指标|未知|相关|情况|不详|未提及|信息|主体|unknown|n/?a|none|null|value|number|[-—]+)$',re.I)
STOP = {'this','that','there','with','from','about','have','will','their','more','than','they','were','when','what','which','also','after','before','only','into','news'}


def complete(subject,action,statement):
    if any(not isinstance(x,str) or not x.strip() or BLANK.fullmatch(x.strip()) for x in (subject,action,statement)):
        return False
    if re.fullmatch(r'[\d%％.,\s+\-年月日]+',subject.strip()):return False
    return not re.fullmatch(r'[\d%％./\s,，年月日+\-]*(?:数量|数值|数据|指标)?[\d%％./\s,，+\-]*',statement)


@lru_cache(maxsize=2)
def parser(lang):
    import spacy
    return spacy.load({'en':'en_core_web_sm','zh':'zh_core_web_sm'}[lang],exclude=['ner','lemmatizer'])


def words(text):
    return {x for x in research.tokens(text)-STOP if not x.isdigit()}


def language(text):
    return 'zh' if len(re.findall('[一-鿿]',text[:2000]))>=min(25,len(text)/5) else 'en'


def units(doc):
    for sent in doc.sents:
        # Split coordinated clauses only if a new explicit subject exists.
        cuts=[sent.start]
        for token in sent:
            if token.dep_=='conj' and token.head==sent.root and any(c.dep_.startswith('nsubj') for c in token.children):
                start=token.left_edge.i
                if start>cuts[-1] and doc[start-1].text in (',',';','，','；','and','but'):
                    cuts.append(start)
        for left,right in zip(cuts,cuts[1:]+[sent.end]):
            while right>left and doc[right-1].text in (',',';','，','；','and','but'):
                right-=1
            if left<right:yield doc[left:right]


def day(text):
    dates=set()
    for y,m,d in re.findall(r'(?<!\d)(\d{4})[-年/](\d{1,2})[-月/](\d{1,2})(?:日|\b)',text):
        try:dates.add(date(int(y),int(m),int(d)).isoformat())
        except ValueError:pass
    months='jan feb mar apr may jun jul aug sep oct nov dec'.split()
    for m,d,y in re.findall(r'\b([A-Za-z]{3,9})\.? (\d{1,2}), (\d{4})\b',text):
        try:dates.add(date(int(y),months.index(m.lower()[:3])+1,int(d)).isoformat())
        except ValueError:pass
    return dates.pop() if len(dates)==1 else ''


def atom(span,offset,record):
    text=span.text.strip()
    if not 10<=len(text)<=350 or NOISE.search(text) or text.endswith(('?','？',':','：','...','…','vs.')):return
    if span.end==span.sent.end and not re.search(r'[。.!！][”"’)]?$',text) and not re.search('[一-鿿]',text):return
    root=span.root
    if root.pos_ not in ('AUX','VERB','ADJ') and root.tag_ not in ('VV','VA','VC','VE'):return
    subject=next((s for s in root.children if s.dep_.startswith('nsubj') and s in span),None)
    if subject is None:return
    noun=span.doc[max(span.start,subject.left_edge.i):min(span.end,subject.right_edge.i+1)].text.strip()
    noun=noun.strip(' ，,')
    if re.match(r'(?i)^(?:this|its|the latter|the former|the first|these|those)\b',noun):return
    if not re.search('[a-zA-Z一-鿿]',noun) or ';' in text or text.startswith(('“','—','"')):return
    if root.pos_=='AUX' and not any(c.dep_ in ('attr','acomp','prep','advmod') for c in root.children):return
    if re.search('[一-鿿]',noun):
        if '，' in noun or len(noun)>32 or text.startswith(('可','并','且')):return
        if not text.endswith(('。','！')):return
        if (subject.tag_=='VV' or subject.pos_=='VERB') and subject.i>span.start:
            earlier=span.doc[subject.left_edge.i:subject.i].text
            if len(earlier)>=2:noun=earlier
        noun=re.sub(r'(?<=部|局|厅|委|院|会|司|校|所)(指导|负责|组织|宣布|要求|决定)$','',noun)
        if not noun or noun not in text:return
        prefix=text[:text.index(noun)].rsplit('，',1)[-1]
        if re.fullmatch('[一-鿿]{1,6}',prefix) and noun.startswith(('公司','集团','大学','银行')):
            noun=prefix+noun
        suffix=re.match(r'\d+[一-鿿A-Za-z]',text[text.index(noun)+len(noun):])
        if suffix:noun+=suffix[0]
    if subject.text.lower()=='you' and any(c.text.lower()=='can' for c in root.children):
        obj=next((c for c in root.children if c.dep_=='dobj' and c.pos_=='PROPN'),None)
        if obj is not None:
            end=obj.right_edge.i+1
            while end<span.end and span.doc[end].pos_=='NUM':end+=1
            noun=span.doc[obj.left_edge.i:end].text
    if ':' in noun or text.endswith(('St.','Dr.','Mr.','Ms.','Mrs.')):return
    if len(noun)>80 or re.search(r"\b(?:who|which)\b",noun,re.I) or re.fullmatch(r"it|this|these|that|they|he|she|there|you|i|we|其|该|这|他|她|它|他们",noun,re.I):
        return
    if not complete(noun,root.text,text):return
    start=offset+span.start_char+len(span.text)-len(span.text.lstrip())
    if record['text'][start:start+len(text)]!=text:return
    quantities=reading.measures(text)
    one=quantities[0] if len(quantities)==1 and not quantities[0]['high'] else None
    kind='观点' if HEDGE.search(text) else ('数据' if quantities else '事实')
    scope=text[root.idx+offset-start+len(root.text):].strip(' ,，。.')
    speaker=record.get('publisher') or record.get('author') or ''
    if kind=='观点' and not speaker:return
    negated=(bool(DENIAL.search(text)) if re.search('[一-鿿]',text)
             else any(t.dep_=='neg' for t in root.children) or bool(DENIAL.search(root.text)))
    context=bool(re.search(r'\b(?:that|this|those|these|both|the same)\s+[a-z]+\b|上述|该项|该笔|前述',text,re.I)
                 or re.match(r'^(?:the (?:deal|agreement|streamer|month)|其|该)',noun,re.I))
    return dict(needs_context=context,statement=text,quote=text,start=start,end=start+len(text),subject=noun,
                action=root.text,scope=scope,claim_type=kind,period=day(text),place='',base='',
                speaker=speaker,role=record.get('role') or '未知',translation='',
                value=one['low'] if one else '',unit=one['unit'] if one else '',
                quantities=quantities,metric=(noun+' '+root.text) if quantities else root.text,
                polarity='否定' if negated else '肯定',extraction='local')


def candidates(d,terms):
    text=d['text']
    title=words(d.get('title',''))
    if terms and not (terms & (title|words(text[:1800]))):return []
    pieces=[(m.start(),m[0]) for m in re.finditer(r'[^\n]+',text[:30000]) if len(m[0].strip())>=10]
    if not pieces:return []
    # A short section label before a colon is not the subject of its sentence.
    trimmed=[]
    for pos,line in pieces:
        prefix=re.match(r'^[A-Za-z ,‑-]{4,50}:\s+(?=[A-Z])',line)
        if prefix:pos+=prefix.end();line=line[prefix.end():]
        trimmed.append((pos,line))
    pieces=trimmed
    with _LOCK:
        nlp=parser(language(text))
        spans=[(pos,span) for (pos,_),doc in zip(pieces,nlp.pipe((line for _,line in pieces),batch_size=16))
               for span in units(doc)]
    out=[]
    for pos,span in spans:
        a=atom(span,pos,d)
        if not a:continue
        pos=a['start']
        w=words(a['quote'])
        overlap=w & terms
        shared=w & title
        if terms and not overlap and not shared and not (d.get('retrieved') and (pos<900 or a['quantities'])):continue
        if terms and pos>3000 and not (words(a['subject']) & terms) and not a['quantities']:continue
        if terms and pos>2000 and len(overlap)<2 and not a['quantities']:continue
        if terms and pos>900 and not overlap and not a['quantities']:continue
        if not overlap and not shared and pos>450 and a['polarity']!='否定' and not a['quantities']:continue
        # Prefer direct answers, named entities and outcomes over context-free numbers.
        score=min(4,len(overlap)*1.5)+min(2,len(shared))+max(0,7-pos/330)
        score+=6*bool(a['quantities'])+2*bool(a['period'])
        if re.search(r'\d,\d{3}\b|\d+万',a['quote']) and overlap:score+=4
        if a['polarity']=='否定':score+=4
        if terms and not overlap and not shared and not d.get('retrieved'):score-=4
        if a['claim_type']=='观点':score-=5
        # Split a shared subject only for a plain, affirmative finite clause.
        # Keep the entire evidence span including the explicit subject.
        clauses=re.split('，',a['quote'])
        if (len(clauses)>1 and a['claim_type']=='事实' and a['polarity']=='肯定'
                and a['subject'] in clauses[0] and a['action'] in clauses[0]
                and not re.search('如果|一旦|虽然|因为|由于|据|称|表示|将|若|否',a['quote'])):
            verbs=[t for t in span if t.dep_=='conj' and t.head==span.root and t.pos_=='VERB']
            if all(any(c.startswith(t.text+'了') for t in verbs) for c in clauses[1:]):
                for i,c in enumerate(clauses):
                    verb=next((t.text for t in verbs if c.startswith(t.text)),a['action'])
                    statement=(a['subject'] if i else '')+c.rstrip('。')+'。'
                    out.append((score,dict(a,statement=statement,action=verb,metric=verb,
                                          scope=c.split(verb,1)[-1].rstrip('。'))))
                continue
        out.append((score,a))
    return sorted(out,key=lambda x:-x[0])


def recover(records,plan,limit=12):
    """Prioritize signed sources. Keep local results out of the model cache."""
    if limit<=0:return 0
    terms=words(' '.join(plan.get('queries') or [plan.get('topic','')]))
    chosen=[];seen=set()
    for d in sorted(records,key=lambda x:not bool(x.get('retrieved'))):
        if d.get('body_state')!='正文' or d.get('atoms'):continue
        key=' '.join(d['text'].split())
        if key in seen:continue
        seen.add(key)
        options=candidates(d,terms)
        for rank,(score,a) in enumerate(options[:7]):
            priority=bool(d.get('retrieved'))
            if score>=(4 if priority else 5):chosen.append((score+12*priority-rank*.6,d,a))
    used={}
    for _,d,a in sorted(chosen,key=lambda x:-x[0]):
        key=' '.join(a['statement'].casefold().split())
        tokens=words(key)
        if key in used or any(len(tokens)>=5 and len(tokens & prev)/len(tokens | prev)>.8
                              and re.findall(r'\d+',key)==re.findall(r'\d+',other)
                              and bool(DENIAL.search(key))==bool(DENIAL.search(other))
                              for other,prev in used.items()):continue
        d.setdefault('atoms',[]).append(a)
        used[key]=tokens
        if len(used)>=limit:break
    return len(used)


def bare_percentage(f):
    return (not f.get('subject') and not f.get('action') and f.get('metric')=='数量'
            and f.get('unit') in ('%','％','个百分点','基点') and f.get('kind')=='数据')


def structure(bundle):
    """Apply the same field and evidence checks to every non-opinion card."""
    docs={d['version_id']:d for d in bundle['versions']}
    rows=[]
    for f in bundle['facts']:
        if f['kind']=='观点':continue
        issues=[]
        if not complete(f.get('subject',''),f.get('action',''),f['proposition']):
            issues.append('缺少主体、动作或完整陈述')
        if f.get('value') and (not f.get('unit') or not f.get('metric') or BLANK.fullmatch(f['metric'])):
            issues.append('数值缺少单位或具体指标')
        def valid(c):
            d=docs.get(c['version_id'])
            return (d and d['body_state']=='正文' and 0<=c['start']<c['end']<=len(d['text'])
                    and len(c['quote'])<=350 and d['text'][c['start']:c['end']]==c['quote'])
        if not any(valid(s['claim']) for s in f['supports']):issues.append('缺少可定位短引文')
        rows.append(dict(id=f['fact_id'],issues=issues))
    return rows
