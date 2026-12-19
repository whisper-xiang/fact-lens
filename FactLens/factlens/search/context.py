"""Evidence-bound, deterministic refinement after extraction and source merging."""
import re
from urllib.parse import urlsplit

from factlens.search import ranking, reading, steps
from factlens.search.local_atoms import day as reading_day

VERSION = 'context-1'
MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December)'
UNCERTAIN = re.compile(r'预计|预期将|或将|有望|据预测|\b(?:are|is|was|were) (?:expected|predicted|forecast) to\b',re.I)
UNCONFIRMED = re.compile(r'尚未(?:正式)?公布|未官宣|知情人士|\b(?:not (?:been )?(?:officially )?(?:announced|confirmed)|sources? (?:said|told)|people familiar|reportedly|not yet confirmed)\b',re.I)
ATTRIBUTED = re.compile(r'据.{0,30}(?:报道|称|透露|消息)|表示|证实|宣布|\b(?:reported|reportedly|said|told|according to|confirmed)\b',re.I)
FRAGMENT = re.compile(r'\b(?:and|or)\s*$',re.I)
RELATIVE = re.compile(r'\b(?:changed little|remained (?:steady|stable)|was unchanged)\b|基本持平|变化不大',re.I)


def anchor(doc, start, end):
    quote=doc['text'][start:end]
    if 0<=start<end<=len(doc['text']) and 0<len(quote)<=350:
        return dict(version_id=doc['version_id'],start=start,end=end,quote=quote)


def prior(doc, claim, text):
    start=doc['text'].rfind(text,0,claim['start'])
    if text and start>=0:
        return anchor(doc,start,start+len(text))


def context_for(f, d, c, query):
    """Resolve literal references only against preceding text. Never copy a query as evidence."""
    text=f['proposition']
    subject=f['subject']
    before=d['text'][:c['start']]
    title=d.get('title','')
    if text.startswith('其') and not text.startswith(('其他','其中','其实','其次','尤其')) and len(subject)>=2 and subject in c['quote'] and subject in before[-400:]:
        return subject+text[1:],subject,prior(d,c,subject)

    if 'during the month' in text and len(before)<1200:
        months=re.findall(r'\b'+MONTH+r'\b',before[:800])
        repeated={m for m in months if months.count(m)>=3 and m in title}
        if len(repeated)==1:
            month=repeated.pop()
            return text.replace('during the month','during '+month),subject,prior(d,c,month)
    if re.search(r'\bboth [a-z]+s\b',text,re.I) and re.fullmatch(
            r'[A-Z][\w.-]*(?: (?:[A-Z][\w.-]*|\d+)){0,5} and [A-Z][\w.-]*(?: (?:[A-Z][\w.-]*|\d+)){0,5}',title):
        if title in before and ranking.terms(title)&query and title.count(' and ')==1:
            intervening=before.rsplit(title,1)[-1]
            if re.search(r'\b[A-Z][a-z]+ and [A-Z][a-z]+\b',intervening):
                return text,subject,None
            new=re.sub(r'\bboth [a-z]+s\b',lambda _:title,text,count=1,flags=re.I)
            return new,title if text.lower().startswith('both ') else subject,prior(d,c,title)

    # Unique explicit period in the immediately preceding sentence.
    if re.match(r'^The month\b',text):
        matches=re.findall(r'\b'+MONTH+r' \d{4}\b',before.rstrip().rsplit('. ',1)[-1])
        if len(set(matches))==1:
            return text.replace('The month',matches[0],1),matches[0],prior(d,c,matches[0])

    # Resolve demonstrative + noun to an explicit, quantified noun phrase.
    for ref in re.finditer(r'\b(?:that|this) ([a-z]{3,})\b',text):
        noun=ref[1]
        last=re.split(r'(?<=[.!?])\s+|\n+',before.strip())[-1]
        matches=re.findall(r'\bthe ((?:[a-z-]+ ){1,3}'+re.escape(noun)+r') (?:of|to|at) (\d+(?:\.\d+)? ?(?:percent|%|million|billion|km|kg))',last)
        if len(matches)==1 and prior(d,c,last) and not re.search(r'\b(?:not|if|might|may|proposed|would)\b',last,re.I):
            phrase,value=matches[0]
            return (text[:ref.start()]+'the '+phrase+' ('+value+')'+text[ref.end():],
                    subject,prior(d,c,last))

    # An explicit context label preserves the separation between premise and quote.
    if re.match(r'^The (?:deal|agreement|decision|announcement|move|transaction)\b',text) and UNCONFIRMED.search(text):
        previous=re.split(r'(?<=[.!?])\s+|\n+',before.strip())[-1]
        lead=re.split(r'\s+[–—]\s+',previous)[0]
        if 15<len(lead)<160 and ranking.terms(lead)&query:
            return '【前文报道：'+lead+'】'+text,subject,prior(d,c,lead)

    # Use the article's lead for a topic label, never as a substituted actor.
    if (re.match(r'^The (?:latest|recent|new) \w+\b',text) or
        re.match(r'^The [A-Z][A-Z.]+ (?:says|said|reports|reported) [a-z]',text) or
        re.match(r'^The [a-z]+er (?:also |previously )?\w+ed\b',text)):
        lead=before[:450]
        names={m[0] for m in re.finditer(r'\b[A-Z][a-zA-Z]{3,}\b',lead)
               if m[0].lower() in query and (m[0] in title or before.count(m[0])>=2)
               and not re.fullmatch(MONTH,m[0])}
        # Prefer repeated proper names over capitalized words in headlines.
        names={n for n in names if re.search(r'\b'+re.escape(n)+r'\b',before) and
               (before.count(n)>=2 or n in title) and not re.search(r'\b'+n.lower()+r'\b',lead)}
        names={n for n in names if n not in text and before.count(n)>=2}
        # A named subject shared by the headline and lead can label the topic.
        # Do not infer that a generic role is the name of that organization.
        first=title.rsplit('|',1)[-1].strip().split()
        if first and first[0] in names and lead.startswith(first[0]+' '):
            names={first[0]}
        if len(names)==1:
            name=names.pop()
            if name not in text and name in before[-1200:]:
                sentences=re.split(r'(?<=[.!?])\s+|\n+',lead)
                source=next((line for line in sentences if name in line and len(line)<=280
                             and line.rstrip('”’"').endswith(('.','!')) and not re.search(r'https?://|[{}]',line)),None)
                if source:
                    return '【原文主题：'+name+'】'+text,subject,prior(d,c,source)
    return text,subject,None


def parts(text, subject, action, kind):
    """Return independent clauses with inherited qualifications. Default to the original."""
    if kind not in ('事实','数据'):
        return [(text,subject,action,kind)]
    # Distribute only predicates that independently apply to both named actors.
    pair=re.fullmatch(r'([A-Z][\w.-]+) and ([A-Z][\w.-]+) ((?:did not |have not |had not |both )?(?:immediately )?(?:respond|reply|comment|decline|confirm|deny|resign|withdraw)\w*\b.+)',text)
    if pair and pair[1]!=pair[2] and not re.search('jointly|together|each other|respectively|either|neither',text,re.I):
        return [(name+' '+pair[3].removeprefix('both '),name,action,kind) for name in pair.group(1,2)]
    # Remove a separate editorial aside from the factual statement. Source remains intact.
    clause=re.split(r', (?:a testament to|driving |fueling |suggesting |underscoring )|\s+[—–]\s+(?:signaling |suggesting |underscoring )',text,maxsplit=1)
    if len(clause)==2 and not ATTRIBUTED.search(clause[1]) and subject in clause[0] and action in clause[0]:
        return [(clause[0].rstrip('.')+'.',subject,action,kind)]
    attributed=re.fullmatch(r'(.+, (?:a source|sources|officials|witnesses) (?:said|told|reported) [^–—]+?)\s+[–—]\s+.+',text,re.I)
    if attributed:
        return [(attributed[1].rstrip('.')+'.',subject,action,kind)]
    # Repeated numerical comparisons share an explicit grammatical head.
    compare=re.fullmatch(r'(.+?\bby )([\d.]+% (?:vs\.?|versus) .+?) and by ([\d.]+% (?:vs\.?|versus) .+)',text)
    if compare and not re.search(r'\b(?:not|if|may|could|unless|without)\b',text,re.I) and subject in compare[1] and action in compare[1]:
        return [(compare[1]+x.rstrip('.,')+'.',subject,action,kind) for x in compare.group(2,3)]
    # A single modal governs two verbs. Require an explicit coordinated object.
    modal=re.fullmatch(r'(.+?\b(?:you|users|developers) can )(\w+) (.+?) and (\w+) (with|using|on) them (.+)',text)
    if modal and ' and ' in subject and subject in modal[3]:
        return [(modal[1]+modal[2]+' '+modal[3]+'.',subject,modal[2],kind),
                (modal[1]+modal[4]+' '+modal[5]+' '+subject+' '+modal[6],subject,modal[4],kind)]
    if re.search(r'如果|可能|虽然|据称|否认|没有|并未|尚未|一旦|假如|计划|拟于|预计',text):
        return [(text,subject,action,kind)]
    # Retain the speaker on predictions as well as the observed state.
    said=re.fullmatch(r'([^，]{2,30}(?:表示|指出|称))([^，]+)，([^，]*(?:有助于|有望|可能会|将会)[^，]*)',text)
    if said:
        return [(said[1]+said[2],subject,'陈述','事实'),(said[1]+said[3],subject,'判断','观点')]
    parallel=re.fullmatch(r'(.+?是)(.+?)，也是(.+)',text)
    # Parallel, independently numbered milestones with a shared named entity.
    if parallel and parallel[1].startswith(('本次','此次','该次')):
        entity=re.split('首次|第[一二三四五六七八九十0-9]+次',parallel[2])[0]
        if len(entity)>=2 and subject.startswith(entity) and re.match('首次|第[一二三四五六七八九十0-9]+次',parallel[3]):
            return [(parallel[1]+entity+x,entity,'是',kind)
                    for x in (parallel[2][len(entity):],parallel[3])]
    # Affirmative serial actions, excluding a trailing evaluation.
    series=re.fullmatch(r'([^，]{1,6}，)?'+re.escape(subject)+r'([^，]+了[^，]+)，([一-鿿]{2,4})了([^，]+)(?:，为[^，]+(?:支撑|保障|基础|贡献))?[。]?',text)
    if series and len(subject)>=2 and not re.search('表示|消息|声称|告诉|指出|称|报道|要求|希望',series[2]):
        return [((series[1] or '')+subject+x.rstrip('。')+'。',subject,v,kind)
                for x,v in [(series[2],action),(series[3]+'了'+series[4],series[3])]]
    if '，将' in text and '并' in action and text.count('，将')==1:
        left,right=text.split('，将')
        source=re.match(r'据[^，]{1,20}(?:消息|报道)，',left)
        head=source[0] if source else ''
        actor=subject if left[len(head):].startswith(subject) else re.split('于|在|从|已|昨日|今日',left[len(head):],maxsplit=1)[0]
        if len(actor)>=2 and subject.startswith(actor) and len(right)>4 and not re.search('报道|表示|称|据',left[len(head):]) and not re.match('会|于|继续|在',right):
            a,b=action.split('并',1)
            if a and b:
                return [(left,subject,a,kind),(head+actor+'将'+right,subject,b,kind)]
    return [(text,subject,action,kind)]


def refine(bundle):
    docs={d['version_id']:d for d in bundle['versions']}
    query=ranking.terms(' '.join(bundle.get('queries') or []))
    protected={e[k] for e in bundle.get('fact_edges',[]) for k in ('from_fact','to_fact')}
    protected.update(fid for e in bundle.get('events',[]) for fid in e.get('fact_ids',[]))
    matched={m['fact'] for m in (bundle.get('origins') or {}).get('matches',[])}
    out=[]
    changes=[]
    for f in bundle['facts']:
        fid=f['fact_id']
        if (f.get('refined') or fid in protected or not f.get('subject') or not f.get('supports')
                or f['kind'] not in ('事实','数据')):
            out.append(f)
            continue
        c=f['supports'][0]['claim']
        doc=docs.get(c['version_id'])
        original=f['proposition']
        if (not doc or doc.get('body_state')!='正文' or not c.get('statement')
                or not 0<=c['start']<c['end']<=len(doc['text'])
                or doc['text'][c['start']:c['end']]!=c['quote']):
            out.append(f)
            continue
        text,subject,ctx=context_for(f,doc,c,query)
        if not ctx:
            text,subject=original,f['subject']
        before=doc['text'][:c['start']]
        after=doc['text'][c['end']:c['end']+300]
        kind=f['kind']
        reasons=[]
        if ctx:reasons.append('同文补全')
        # When the event preceding a measured change is separately reported,
        # keep the measurement independent of that event's confirmation status.
        change=re.fullmatch(r'([^，]+)后，([^，]+)',text)
        if (change and len(f['supports'])==1 and kind=='数据' and f.get('value') and subject in c['quote']
                and f['value'] in change[2] and ' after ' in c['quote']
                and subject in c['quote'].split(' after ')[0] and not ATTRIBUTED.search(text)
                and reading.measures(change[2]) and reading.matches(change[2],c['quote'].split(' after ')[0])):
            text=subject+change[2]
            reasons.append('分离时间从句')
        if len(f['supports'])==1 and c.get('extraction')=='local' and text==c['quote'] and text[:1].islower() and FRAGMENT.search(before):
            # A line break inside a coordinated noun phrase can change a number's denominator.
            prefix=re.split(r'(?<=[.!?])\s+',before)[-1]
            if not re.search(r'[,;]\s*(?:and|or)\s*$',prefix) and reading.measures(text):
                expanded=anchor(doc,c['start']-len(prefix),c['end'])
                if expanded and prefix.strip() and not re.search(r'\b(?:not|never|if|unless)\b',prefix,re.I):
                    ctx=expanded
                    text=' '.join(expanded['quote'].split())
                    subject=text.split(' '+f['action']+' ',1)[0]
                    reasons.append('还原统计范围')
                    if re.search(r'\b(?:those|these|such)\b',prefix,re.I):
                        line=re.split(r'(?<=[.!?])\s+',before[:-len(prefix)].strip())[-1]
                        combined=anchor(doc,len(before[:-len(prefix)].rstrip())-len(line),c['end'])
                        if combined and line and line in combined['quote'] and re.search(r'\d',line):
                            ctx=combined
                            text='【前文范围：'+line+'】'+text
            elif fid not in matched and RELATIVE.search(text) and not f.get('period') and not re.search(r'\d|since|compared|during|from ',text,re.I):
                bundle['clues'].append(dict(title=original,reason='比较基准与时间不明确',url=c.get('url',''),
                    version_id=c['version_id'],start=c['start'],end=c['end'],channel='语义复核'))
                changes.append(dict(parent=fid,original=original,reasons=['转待核线索'],children=[]))
                continue
        if UNCERTAIN.search(text) and (re.match(r'预计|预期|或将|有望|据预测',text) or
                                       re.search(r'\b(?:are|is|was|were) (?:expected|predicted|forecast) to\b',text,re.I)):
            kind='观点'
            reasons.append('预测单列')
        rows=parts(text,subject,f['action'],kind) if len(f['supports'])==1 else [(text,subject,f['action'],kind)]
        # A title may suggest a topic, but require a second in-body mention
        # of the coordinated entities before displaying it as context.
        if not ctx and len(rows)>1 and re.search('相关|上述|该批|这两',original):
            title=doc.get('title','')
            for size in range(min(len(title),48),4,-1):
                pair=title[:size]
                match=re.search(re.sub('[和与及]','[和与及、]',re.escape(pair)),before[len(title):])
                if not match:continue
                pair=match[0]
                at=before.rfind(pair)
                if at>len(title) and re.fullmatch(r'[\w·-]{2,24}(?:和|与|及|、)[\w·-]{2,24}',pair):
                    ctx=prior(doc,c,pair)
                    rows=[('【原文主题：'+pair+'】'+t,a,v,l) for t,a,v,l in rows]
                    reasons.append('同文补全')
                    break
        # Attach a single adjacent timestamp to a demonstrative event only
        # when both sentences name the same subject and no competing date exists.
        if not ctx and len(f['supports'])==1 and text.startswith(('该次','此次','本次')) and c['quote'].startswith(('这是','此次','本次','该次')):
            previous=re.split(r'[。！？\n]',before.rstrip().rstrip('。'))[-1]
            dates=re.findall(r'(?:\d{4}年)?\d{1,2}月\d{1,2}日(?:\d{1,2}时(?:\d{1,2}分)?)?',previous)
            names={actor for _,actor,_,_ in rows}
            if (len(dates)==1 and len(names)==1 and subject in c['quote']
                    and all(len(name)>=3 and previous.count(name)==1 for name in names) and prior(doc,c,previous)
                    and not re.search(r'预计|可能|计划|未能|原定|如果|假如|取消|推迟|改期|拟于|将于',previous)):
                ctx=prior(doc,c,previous)
                rows=[(dates[0]+'的'+t[2:],a,v,l) for t,a,v,l in rows]
                reasons.append('补充前句时间')
        if len(rows)>1:reasons.append('拆分独立主张')
        elif rows[0][0]!=text:reasons.append('分离评价')
        publisher=doc.get('publisher') or urlsplit(doc.get('url','')).hostname
        attribution=''
        if publisher and len(f['supports'])==1 and '分离时间从句' not in reasons and not ATTRIBUTED.search(original) and (
                UNCONFIRMED.search(after) or re.search(r'\b(?:won|landed|secured|acquired|awarded)\b',c['quote'],re.I)):
            if re.search(r'赢得|击败|拿下|获得|收购|\b(?:won|landed|secured|acquired|awarded)\b',original,re.I):
                attribution='据'+publisher+'报道，'
                reasons.append('保留报道归属')
        if not reasons:
            out.append(f)
            continue
        children=[]
        for i,(statement,actor,verb,label) in enumerate(rows):
            statement=attribution+statement
            # Retain the anchor for references already verified by origin tracking.
            child_id=fid if not i and fid in matched else steps.fact_id((VERSION,fid,i,statement))
            children.append(child_id)
            fields=dict(subject=actor,action=verb)
            if '补充前句时间' in reasons:
                fields['period']=reading_day(statement)
            if len(rows)>1 or statement!=original:
                fields['scope']=statement
                if '还原统计范围' in reasons:
                    fields.update(metric=actor+' '+verb,value='',unit='')
                if len(rows)>1:
                    fields.update(metric=verb,value='',unit='')
                    if '补充前句时间' not in reasons and f.get('period') and f['period']!=reading_day(statement):
                        fields['period']=''
            supports=[]
            for s in f['supports']:
                claim=s['claim']
                if len(f['supports'])==1:
                    config=VERSION+'-'+child_id
                    claim=dict(claim,**fields,statement=statement,claim_type=label,
                               parent_statement=original,config=config,
                               needs_context=('【原文主题' in statement and label!='观点' and
                                              bool(re.search('The (?:latest|recent|new|[a-z]+er) ',statement))))
                    if ctx:claim['context']=ctx
                    if len({row[1] for row in rows})>1:claim['multiple_actors']=True
                    if len(rows)>1 or '还原统计范围' in reasons or '分离时间从句' in reasons:
                        claim['quantities']=[q for q in claim.get('quantities',[]) if q['raw'] in statement]
                    if label=='观点' and not claim.get('speaker'):claim['speaker']=actor if '称' in statement else publisher or actor
                    s=dict(s,claim=claim,support_id=steps.claim_id(claim['version_id'],claim['start'],claim['end'],config))
                elif ctx and claim['version_id']==ctx['version_id']:
                    s=dict(s,claim=dict(claim,context=ctx))
                supports.append(dict(s,fact_id=child_id))
            out.append(dict(f,**fields,fact_id=child_id,kind=label,proposition=statement,supports=supports,
                            refined=VERSION,context=ctx,refinement=reasons,parent_fact=fid))
        changes.append(dict(parent=fid,original=original,reasons=reasons,children=children))
    if changes:
        if bundle.get('recall'):
            bundle['recall']['added']=sum(f.get('change')=='全文新增候选' for f in out)
        bundle['stats']['context_changes']=len(changes)
        bundle['stats']['context_splits']=sum(len(r['children'])>1 for r in changes)
        bundle['facts']=out
        bundle['supports']=[s for f in out for s in f['supports']]
        bundle['claims']=[s['claim'] for s in bundle['supports']]
        bundle.setdefault('refinements',[]).extend(changes)
    # Only affect the overview. Keep the full set visible and in the denominator.
    for f in bundle['facts']:
        if not query or not f.get('supports') or not all(
                s['claim'].get('extraction')=='local' for s in f['supports']):
            continue
        text=f['proposition']
        topic_hits=ranking.terms(text)&query
        published=ranking.day(f.get('published'))
        event=ranking.day(f.get('period'))
        old=event and published and (published-event).days>90
        if (not topic_hits and not f.get('context') and not f.get('refined')) or (old and not ranking.terms(f.get('subject',''))&query):
            f['background_only']=True
        else:
            f.pop('background_only',None)
    return bundle
