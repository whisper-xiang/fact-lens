"""Local evidence library. Original characters stay fixed; search uses a separate token field."""
import hashlib,json,re,sqlite3,uuid
import factlens.queue.jobs as jobs
import factlens.research.research as research
import factlens.search.reading as reading
import factlens.search.ranking as ranking

PARSER='factlens-1'
READ_KINDS=('PDF 文本节选','网页正文节选','正文')
SNIPPET_KINDS=('摘要','搜索摘要','插件摘要','英文摘要')
DOMAIN=('剪刀差','工农剪刀差','农业剩余','统购统销','收购价','返销')
FAILURES=('未检出','未读到','模型失败','校验丢弃','审稿排除')

def ensure():
    jobs.query('''CREATE TABLE IF NOT EXISTS documents(
        doc_id TEXT PRIMARY KEY,canonical_key TEXT UNIQUE,title TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS aliases(
        doc_id TEXT,alias TEXT,PRIMARY KEY(doc_id,alias))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS document_versions(
        version_id TEXT PRIMARY KEY,doc_id TEXT NOT NULL,content_hash TEXT NOT NULL,text TEXT NOT NULL,
        kind TEXT,parser TEXT,text_layer TEXT,source_url TEXT,fetched_at TEXT,access_state TEXT,
        UNIQUE(doc_id,content_hash))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS passages(
        passage_id TEXT PRIMARY KEY,version_id TEXT NOT NULL,page INTEGER,start INTEGER NOT NULL,
        end INTEGER NOT NULL,text_hash TEXT NOT NULL,text TEXT NOT NULL,UNIQUE(version_id,start,end))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS run_sources(
        run_id TEXT,display_no INTEGER,version_id TEXT NOT NULL,PRIMARY KEY(run_id,display_no))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS citations(
        run_id TEXT,display_no INTEGER,passage_id TEXT,start INTEGER,end INTEGER,quote_hash TEXT,
        PRIMARY KEY(run_id,display_no,quote_hash))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS facts(
        fact_id TEXT PRIMARY KEY,run_id TEXT,claim TEXT,subject TEXT,period TEXT,metric TEXT,
        value TEXT,unit TEXT,method TEXT,author TEXT,origin TEXT,status TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS evidence(
        fact_id TEXT,passage_id TEXT,relation TEXT,PRIMARY KEY(fact_id,passage_id,relation))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS outcomes(
        outcome_id INTEGER PRIMARY KEY,run_id TEXT,scope TEXT,ref TEXT,kind TEXT,detail TEXT)''')
    jobs.query('''CREATE VIRTUAL TABLE IF NOT EXISTS passage_fts USING fts5(passage_id UNINDEXED,tokens)''')
    _fact_schema()

def _id(*parts):
    return hashlib.sha256('\n'.join(str(p) for p in parts).encode()).hexdigest()[:32]

def _num_tokens(text):
    norm=re.sub(r'(\d)[·‧∙](?=\d)',r'\1.',text or '')
    return [item.replace('.','d') for item in re.findall(r'\d+(?:\.\d+)?',norm)]

def tokens(text,title=''):
    blob=(text or '')+'\n'+(title or '')
    out=[]
    out.extend(word.lower() for word in re.findall(r'[A-Za-z]{2,}',blob))
    out.extend(_num_tokens(blob))
    for run in re.findall(r'[一-鿿]{2,}',blob):
        out.extend(run[i:i+2] for i in range(len(run)-1))
        out.extend(term for term in DOMAIN if term in run)
    return ' '.join(dict.fromkeys(out))

def match_query(text):
    text=(text or '').strip()
    if not text:return ''
    parts=[]
    parts.extend(_num_tokens(text))
    parts.extend(word.lower() for word in re.findall(r'[A-Za-z]{2,}',text))
    for run in re.findall(r'[一-鿿]{2,}',text):
        grams=[run[i:i+2] for i in range(len(run)-1)]
        if grams:parts.append('"' + ' '.join(grams) + '"')
    return ' AND '.join(parts)

def _layer(doc):
    if doc.get('kind')=='PDF 文本节选':return '有文字层'
    if '乱码' in str(doc.get('access') or ''):return '无文字层'
    return '未知'

def _kept_quotes(saved):
    found=set()
    for row in saved.get('rows') or []:
        if not isinstance(row,dict):continue
        for item in row.get('e') or []:
            if isinstance(item,(list,tuple)) and len(item)>=2 and isinstance(item[1],str):found.add(item[1])
    return found

def _page_at(text,offset):
    page=None
    for start,piece,current in research.parts(text or ''):
        if current is not None:page=current
        if start<=offset<start+len(piece):return current if current is not None else page
    return None

def _outcome(db,run_id,scope,ref,kind,detail):
    db.execute('INSERT INTO outcomes(run_id,scope,ref,kind,detail) VALUES (?,?,?,?,?)',
               (run_id,scope,str(ref)[:80],kind,str(detail or '')[:120]))

def _passage(db,version_id,start,end,text,page,title):
    passage_id=_id('p',version_id,start,end)
    if db.execute('SELECT 1 FROM passages WHERE passage_id=?',(passage_id,)).fetchone():return passage_id
    db.execute('''INSERT INTO passages(passage_id,version_id,page,start,end,text_hash,text)
                  VALUES (?,?,?,?,?,?,?)''',(passage_id,version_id,page,start,end,_id('t',text),text))
    db.execute('INSERT INTO passage_fts(passage_id,tokens) VALUES (?,?)',(passage_id,tokens(text,title)))
    return passage_id

def summary(run_id):
    counts={kind:0 for kind in FAILURES}
    for row in jobs.query('SELECT kind,COUNT(*) AS n FROM outcomes WHERE run_id=? GROUP BY kind',(run_id,)):
        if row['kind'] in counts:counts[row['kind']]=row['n']
    return counts

def ingest(run_id,saved):
    """Index one saved report. Repeating the same text does not add documents, versions or passages."""
    if not isinstance(saved,dict) or not isinstance(saved.get('docs'),list):return
    ensure()
    kept=_kept_quotes(saved)
    def tx(db):
        db.execute('DELETE FROM outcomes WHERE run_id=?',(run_id,))
        for note in saved.get('notes') or []:
            if isinstance(note,str) and re.search(r'模型|方舟|审稿未完成|返回结构|超时|未完成',note):
                _outcome(db,run_id,'run','','模型失败',note)
        for item in saved.get('screened') or []:
            if not isinstance(item,dict):continue
            for line in item.get('removed') or []:
                if isinstance(line,str) and line.strip():
                    _outcome(db,run_id,'paragraph',item.get('chapter'),'校验丢弃',line.strip())
        for item in saved.get('review') or []:
            if not isinstance(item,dict):continue
            if item.get('decision') in ('排除','移入附录','待核对'):
                _outcome(db,run_id,'paragraph',item.get('question'),'审稿排除',item.get('reason') or item.get('decision'))
            for line in item.get('removed') or []:
                if isinstance(line,str) and line.strip():
                    _outcome(db,run_id,'paragraph',item.get('question'),'校验丢弃',line.strip())
        versions={}
        for index,doc in enumerate(saved['docs']):
            if not isinstance(doc,dict):continue
            url=doc.get('url') if isinstance(doc.get('url'),str) else ''
            if doc.get('source')=='手动导入' or not url:continue
            key=research.identity(doc)
            if not key or key=='?':continue
            title=str(doc.get('title') or '')[:300]
            text=doc.get('text') if isinstance(doc.get('text'),str) else ''
            doc_id=_id('doc',key)
            db.execute('INSERT OR IGNORE INTO documents(doc_id,canonical_key,title) VALUES (?,?,?)',(doc_id,key,title))
            db.execute('INSERT OR IGNORE INTO aliases(doc_id,alias) VALUES (?,?)',(doc_id,url[:500]))
            digest=_id('body',text)
            version_id=_id('ver',doc_id,digest)
            db.execute('''INSERT OR IGNORE INTO document_versions(
                version_id,doc_id,content_hash,text,kind,parser,text_layer,source_url,fetched_at,access_state)
                VALUES (?,?,?,?,?,?,?,?,?,?)''',
                (version_id,doc_id,digest,text,doc.get('kind') or '',PARSER,_layer(doc),url[:500],
                 str(doc.get('date') or saved.get('time') or '')[:40],str(doc.get('access') or doc.get('kind') or '')[:80]))
            db.execute('INSERT OR IGNORE INTO run_sources(run_id,display_no,version_id) VALUES (?,?,?)',
                       (run_id,index+1,version_id))
            versions[index]=version_id
            kind=doc.get('kind') or ''
            access=str(doc.get('access') or '')
            failed=bool(re.search(r'HTTP|访问受限|连接失败|解析失败|无可用',access))
            if kind=='标题' or (not text.strip() and not failed):
                _outcome(db,run_id,'document',index+1,'未检出',access or '无正文')
            elif kind in SNIPPET_KINDS or failed:
                _outcome(db,run_id,'document',index+1,'未读到',access or kind or '仅有摘要')
            for start,piece,page in research.parts(text):
                _passage(db,version_id,start,start+len(piece),piece,page,title)
        for row in saved.get('rows') or []:
            if not isinstance(row,dict):continue
            evidence=row.get('e') or []
            locations=row.get('locations') or []
            for n,item in enumerate(evidence):
                if not isinstance(item,(list,tuple)) or len(item)<2:continue
                doc_index,quote=item[0],item[1]
                if type(doc_index) is not int or not isinstance(quote,str) or not quote:continue
                if doc_index not in versions:
                    _outcome(db,run_id,'citation',doc_index+1,'未检出','无证据定位')
                    continue
                version_id=versions[doc_index]
                body=db.execute('SELECT text FROM document_versions WHERE version_id=?',(version_id,)).fetchone()['text']
                offset=None
                if n<len(locations) and isinstance(locations[n],str) and '.' in locations[n]:
                    try:candidate=int(locations[n].split('.')[-1])
                    except ValueError:candidate=None
                    if candidate is not None and 0<=candidate<=len(body) and body[candidate:candidate+len(quote)]==quote:
                        offset=candidate
                if offset is None:
                    found=body.find(quote)
                    offset=found if found>=0 else None
                if offset is None:
                    _outcome(db,run_id,'citation',doc_index+1,'未检出','无证据定位')
                    continue
                end=offset+len(quote)
                passage=db.execute('''SELECT passage_id FROM passages WHERE version_id=? AND start<=? AND end>=?
                                      ORDER BY start LIMIT 1''',(version_id,offset,end)).fetchone()
                title=str(saved['docs'][doc_index].get('title') or '')
                passage_id=passage['passage_id'] if passage else _passage(db,version_id,offset,end,quote,_page_at(body,offset),title)
                db.execute('''INSERT OR IGNORE INTO citations(run_id,display_no,passage_id,start,end,quote_hash)
                              VALUES (?,?,?,?,?,?)''',(run_id,doc_index+1,passage_id,offset,end,_id('q',quote)))
        for fact in saved.get('facts') or []:
            if not isinstance(fact,dict) or not isinstance(fact.get('claim'),str) or not fact.get('claim'):continue
            fact_id=_id('f',run_id,fact.get('claim'),fact.get('value'),fact.get('unit'))
            quotes=[s.get('quote') for s in fact.get('sources') or [] if isinstance(s,dict) and isinstance(s.get('quote'),str)]
            status='通过' if any(quote in kept for quote in quotes) else '候选'
            db.execute('''INSERT OR IGNORE INTO facts(
                fact_id,run_id,claim,subject,period,metric,value,unit,method,author,origin,status)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                (fact_id,run_id,fact['claim'][:220],str(fact.get('subject') or '')[:80],str(fact.get('period') or '')[:80],
                 str(fact.get('metric') or '')[:80],str(fact.get('value') or '')[:40],str(fact.get('unit') or '')[:20],
                 str(fact.get('method') or '')[:80],str(fact.get('author') or '')[:80],str(fact.get('origin') or '')[:20],status))
            relation='转引' if fact.get('origin')=='转引' else '支持'
            for source in fact.get('sources') or []:
                if not isinstance(source,dict) or type(source.get('doc')) is not int:continue
                version_id=versions.get(source['doc'])
                quote=source.get('quote')
                if not version_id or not isinstance(quote,str):continue
                body=db.execute('SELECT text FROM document_versions WHERE version_id=?',(version_id,)).fetchone()['text']
                offset=source.get('offset')
                if offset is None:offset=body.find(quote)
                if type(offset)!=int or offset<0 or body[offset:offset+len(quote)]!=quote:continue
                passage=db.execute('''SELECT passage_id FROM passages WHERE version_id=? AND start<=? AND end>=?
                                      ORDER BY start LIMIT 1''',(version_id,offset,offset+len(quote))).fetchone()
                if passage:
                    db.execute('INSERT OR IGNORE INTO evidence(fact_id,passage_id,relation) VALUES (?,?,?)',
                               (fact_id,passage['passage_id'],relation))
    jobs.transaction(tx)

def rebuild():
    ensure()
    def tx(db):
        db.execute('DELETE FROM passage_fts')
        rows=db.execute('''SELECT p.passage_id,p.text,d.title FROM passages p
                           JOIN document_versions v ON v.version_id=p.version_id
                           JOIN documents d ON d.doc_id=v.doc_id''').fetchall()
        for row in rows:
            db.execute('INSERT INTO passage_fts(passage_id,tokens) VALUES (?,?)',(row['passage_id'],tokens(row['text'],row['title'])))
    jobs.transaction(tx)

def search(text,limit=12):
    ensure()
    query=match_query(text)
    if not query:return []
    try:
        rows=jobs.query('SELECT passage_id FROM passage_fts WHERE passage_fts MATCH ? ORDER BY rank LIMIT ?',(query,limit))
    except sqlite3.OperationalError:
        return []
    out=[];seen=set()
    for row in rows:
        if row['passage_id'] in seen:continue
        seen.add(row['passage_id'])
        item=read_passage(row['passage_id'])
        if item and not item.get('mismatch'):out.append(item)
    return out

def read_passage(passage_id):
    rows=jobs.query('''SELECT p.passage_id,p.version_id,p.page,p.start,p.end,p.text,v.text AS body,v.kind,v.access_state,
                       v.source_url,d.title FROM passages p
                       JOIN document_versions v ON v.version_id=p.version_id
                       JOIN documents d ON d.doc_id=v.doc_id WHERE p.passage_id=?''',(passage_id,))
    if not rows:return None
    row=rows[0]
    start,end=row['start'],row['end']
    original=row['body'][start:end]
    if original!=row['text']:return dict(passageId=passage_id,mismatch=True,detail='定位不一致')
    return dict(passageId=passage_id,versionId=row['version_id'],title=row['title'],kind=row['kind'],
                access=row['access_state'],url=row['source_url'],page=row['page'],start=start,end=end,
                text=original,before=row['body'][max(0,start-200):start],after=row['body'][end:end+200])

def citation_span(run_id,display_no,quote):
    rows=jobs.query('''SELECT c.start,c.end,v.text FROM citations c
                       JOIN run_sources s ON s.run_id=c.run_id AND s.display_no=c.display_no
                       JOIN document_versions v ON v.version_id=s.version_id
                       WHERE c.run_id=? AND c.display_no=? AND c.quote_hash=?''',
                    (run_id,display_no,_id('q',quote)))
    if not rows:return None
    row=rows[0]
    return row['text'][row['start']:row['end']]

def enrich(x):
    """Reuse public originals, keeping online source numbers and newer full texts intact."""
    docs=x['docs']
    by_key={research.identity(d):i for i,d in enumerate(docs)}
    stats=x['libraryStats']=dict(matched=0,added=0,upgraded=0,shared=0,used=0)
    query=match_query(x['q'])
    if not query:return
    # Use chapter vocabulary for variant names, keeping an anchor in the original topic.
    anchor=research.tokens(x['q'])
    terms=[w for chapter in x.get('questions',[]) for w in chapter.get('terms',[])
           if len(w)>=3 and research.tokens(w)&anchor and match_query(w)]
    # A recurring term shared with the topic can survive changes in word order
    # or inserted modifiers. Require two distinct chapter terms, never a lone bigram.
    terms=list(dict.fromkeys(terms))
    stems=[]
    for run in re.findall('[一-鿿]{3,}',x['q']):
        for size in range(min(len(run),8),2,-1):
            for i in range(len(run)-size+1):
                phrase=run[i:i+size]
                if not any(phrase in stem for stem in stems) and sum(phrase in w for w in terms)>=2:
                    stems.append(phrase)
    queries=[query]+[match_query(w) for w in stems[:3]+terms[:12]]
    hits=[]
    for term in dict.fromkeys(queries):
        hits.extend(jobs.query('''SELECT p.version_id,p.start,p.end FROM passage_fts
        JOIN passages p ON p.passage_id=passage_fts.passage_id
        JOIN document_versions v ON v.version_id=p.version_id
        WHERE passage_fts MATCH ? AND v.kind IN ('正文','PDF 文本节选','网页正文节选')
        ORDER BY rank LIMIT 160''',(term,)))
    ranges={}
    for h in hits:
        ranges.setdefault(h['version_id'],[]).append([h['start'],h['end']])
    seen=set()
    bodies={hashlib.sha256(d['text'].encode()).digest() for d in docs if d['kind'] in READ_KINDS}
    for vid,spans in ranges.items():
        row=jobs.query('''SELECT d.title,d.canonical_key,v.kind,v.source_url,v.text,v.access_state
                          FROM document_versions v JOIN documents d USING(doc_id) WHERE version_id=?''',(vid,))[0]
        key=row['canonical_key']
        if key in seen or row['kind'] not in READ_KINDS or not row['source_url'].startswith(('https://','http://')):continue
        doc=dict(title=row['title'],text=row['text'],url=row['source_url'],kind=row['kind'],
                 source='本地资料库',access=row['access_state'],attempted=True)
        if research.identity(doc)!=key:continue
        seen.add(key)
        stats['matched']+=1
        if key in by_key:
            current=docs[by_key[key]]
            if current['text']==doc['text']:
                stats['shared']+=1
            elif current['kind'] in READ_KINDS:continue
            else:
                current.update(doc)
                stats['upgraded']+=1
            doc=current
        else:
            digest=hashlib.sha256(doc['text'].encode()).digest()
            if stats['added']>=24 or digest in bodies:continue
            bodies.add(digest)
            docs.append(doc)
            stats['added']+=1
        doc.update(libraryVersion=vid,librarySpans=spans)
    # Only raw evidence goes back into research. Card summaries never become sources.
    import factlens.research.studies as studies
    indexed=[dict(vid=d['libraryVersion'],n=i) for i,d in enumerate(docs) if d.get('libraryVersion')]
    for item in studies.read_cards(indexed):
        if 'card' in item:
            docs[item['n']]['studyOffsets']=sorted({r['start'] for entry in item['card']['items'] for r in entry['refs']})


def locations(run_id):
    """Only expose context links whose stored offsets still resolve to the cited text."""
    rows=jobs.query("""SELECT c.display_no,c.passage_id,c.start,c.end,c.quote_hash,p.page,
                       substr(v.text,c.start+1,c.end-c.start) AS quote FROM citations c
                       JOIN passages p ON p.passage_id=c.passage_id
                       JOIN run_sources s ON s.run_id=c.run_id AND s.display_no=c.display_no AND s.version_id=p.version_id
                       JOIN document_versions v ON v.version_id=p.version_id WHERE c.run_id=?""",(run_id,))
    return {(r['display_no']-1,r['quote']):dict(passageId=r['passage_id'],page=r['page'],start=r['start'],end=r['end'])
            for r in rows if _id('q',r['quote'])==r['quote_hash']}


def _fact_schema():
    jobs.query('''CREATE TABLE IF NOT EXISTS news_events(
        event_id TEXT PRIMARY KEY,subject TEXT,place TEXT,action TEXT,period TEXT,parent_id TEXT,note TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS publishers(
        publisher_id TEXT PRIMARY KEY,name TEXT NOT NULL,region TEXT,basis TEXT,group_name TEXT,aliases TEXT,verified_at TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS source_records(
        record_id TEXT PRIMARY KEY,version_id TEXT NOT NULL,publisher_id TEXT,language TEXT,author TEXT,
        published_at TEXT,published_raw TEXT,published_tz TEXT,updated_at TEXT,fetched_at TEXT,
        access TEXT,url TEXT,body_state TEXT,UNIQUE(version_id))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS claims(
        claim_id TEXT PRIMARY KEY,version_id TEXT NOT NULL,speaker TEXT,claim_type TEXT,subject TEXT,predicate TEXT,
        object TEXT,value TEXT,unit TEXT,period TEXT,scope TEXT,method TEXT,start INTEGER,end INTEGER,quote TEXT,
        extract_config TEXT NOT NULL,polarity TEXT,UNIQUE(version_id,start,end,extract_config))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS canonical_facts(
        fact_id TEXT PRIMARY KEY,proposition TEXT NOT NULL,metric TEXT,unit TEXT,period TEXT,scope TEXT,
        status TEXT,first_seen TEXT,last_seen TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS fact_topics(
        fact_id TEXT,topic TEXT,event_id TEXT,PRIMARY KEY(fact_id,topic))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS fact_support(
        fact_id TEXT,claim_id TEXT,role TEXT,chain_id TEXT,quote TEXT,start INTEGER,end INTEGER,reason TEXT,
        PRIMARY KEY(fact_id,claim_id,role))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS source_edges(
        edge_id TEXT PRIMARY KEY,from_version TEXT,to_version TEXT,kind TEXT,evidence TEXT,judgment TEXT,revoked INTEGER DEFAULT 0)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS fact_edges(
        edge_id TEXT PRIMARY KEY,from_fact TEXT,to_fact TEXT,kind TEXT,basis TEXT,since TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS search_snapshots(
        snapshot_id TEXT PRIMARY KEY,search_id TEXT NOT NULL,scope_hash TEXT NOT NULL,channels TEXT,watermark TEXT,
        members TEXT,rank_reason TEXT,created TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS research_inputs(
        input_id TEXT PRIMARY KEY,run_id TEXT UNIQUE,snapshot_id TEXT,selection TEXT,scope TEXT,budget INTEGER,
        idempotency_key TEXT UNIQUE,body_hash TEXT,created TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS research_evidence(
        run_id TEXT,version_id TEXT,claim_id TEXT,origin TEXT,reason TEXT,fetched_at TEXT,
        PRIMARY KEY(run_id,version_id,claim_id,origin))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS report_fact_links(
        report_id TEXT,paragraph INTEGER,fact_id TEXT,claim_id TEXT,version_id TEXT,
        PRIMARY KEY(report_id,paragraph,fact_id,claim_id))''')
    jobs.query('''CREATE TABLE IF NOT EXISTS fact_revision_candidates(
        candidate_id TEXT PRIMARY KEY,fact_id TEXT,evidence_id TEXT,relation TEXT,reason TEXT,status TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS extract_cache(
        cache_key TEXT PRIMARY KEY,version_id TEXT,config TEXT,claims_json TEXT,unread TEXT,created TEXT)''')
    jobs.query('''CREATE TABLE IF NOT EXISTS channel_log(
        log_id INTEGER PRIMARY KEY,search_id TEXT,channel TEXT,region TEXT,role TEXT,language TEXT,
        request TEXT,status TEXT,hits INTEGER,created TEXT)''')
    jobs.query('CREATE INDEX IF NOT EXISTS idx_canonical_prop ON canonical_facts(proposition)')
    jobs.query('CREATE INDEX IF NOT EXISTS idx_claims_version ON claims(version_id)')
    jobs.query('CREATE INDEX IF NOT EXISTS idx_snap_search ON search_snapshots(search_id)')


def backfill_legacy():
    """Copy locatable legacy facts once. This path never calls a model."""
    ensure()
    import factlens.search.steps as steps
    located=jobs.query('''SELECT f.claim,f.subject,f.period,f.metric,f.value,f.unit,f.method,f.author,f.origin,
                                 p.version_id,p.start,p.end,p.text FROM facts f
                          JOIN evidence e ON e.fact_id=f.fact_id JOIN passages p ON p.passage_id=e.passage_id''')
    for row in located:
        if not row['text']:continue
        claim_id=steps.claim_id(row['version_id'],row['start'],row['end'])
        fact_id=steps.fact_id(('legacy',row['claim'],row['subject'],row['period'],row['metric'],row['value'],row['unit']))
        jobs.query('''INSERT OR IGNORE INTO claims(claim_id,version_id,speaker,claim_type,subject,predicate,object,value,unit,period,scope,method,start,end,quote,extract_config,polarity)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                   (claim_id,row['version_id'],row['author'] or '','事实',row['subject'] or '',row['metric'] or '',row['claim'] or '',
                    row['value'] or '',row['unit'] or '',row['period'] or '',row['method'] or '',row['origin'] or '',row['start'],row['end'],row['text'],steps.EXTRACT,'肯定'))
        jobs.query('''INSERT OR IGNORE INTO canonical_facts(fact_id,proposition,metric,unit,period,scope,status,first_seen,last_seen)
                      VALUES (?,?,?,?,?,?,?,?,?)''',
                   (fact_id,row['claim'] or '',row['metric'] or '',row['unit'] or '',row['period'] or '',row['method'] or '','单一来源',jobs.now(),jobs.now()))
        jobs.query('INSERT OR IGNORE INTO fact_support(fact_id,claim_id,role,chain_id,quote,start,end,reason) VALUES (?,?,?,?,?,?,?,?)',
                   (fact_id,claim_id,'支持','',row['text'],row['start'],row['end'],'历史回填'))
    for row in jobs.query('''SELECT f.fact_id,f.claim FROM facts f WHERE NOT EXISTS(SELECT 1 FROM evidence e WHERE e.fact_id=f.fact_id)'''):
        jobs.query('INSERT OR IGNORE INTO fact_revision_candidates(candidate_id,fact_id,evidence_id,relation,reason,status) VALUES (?,?,?,?,?,?)',
                   (_id('review',row['fact_id']),row['fact_id'],'','缺出处','缺出处，排队复核','待复核'))


def cache_extract(version,bundle_claims):
    """Reuse an extract when the version and extract config are unchanged."""
    import factlens.search.steps as steps
    key=steps.cache_key(version['version_id'])
    found=jobs.query('SELECT claims_json FROM extract_cache WHERE cache_key=?',(key,))
    if found:return True
    own=[claim for claim in bundle_claims if claim['version_id']==version['version_id']]
    jobs.query('INSERT OR IGNORE INTO extract_cache(cache_key,version_id,config,claims_json,unread,created) VALUES (?,?,?,?,?,?)',
               (key,version['version_id'],steps.EXTRACT,json.dumps(own,ensure_ascii=False),json.dumps(version.get('unread') or []),jobs.now()))
    return False


def save_bundle(search_id,bundle,partial,elapsed_ms,cache_hits,extract_misses,model_calls):
    import factlens.search.steps as steps
    ensure()
    snapshot_id=uuid.uuid4().hex
    for item in bundle['versions']:
        if not item.get('url') and not item.get('text'):continue
        doc_id=_id('d',item.get('url') or item.get('title') or item['version_id'])
        jobs.query('INSERT OR IGNORE INTO documents(doc_id,canonical_key,title) VALUES (?,?,?)',(doc_id,item.get('url') or doc_id,item.get('title') or '未命名'))
        if item.get('text'):
            jobs.query('''INSERT OR IGNORE INTO document_versions(version_id,doc_id,content_hash,text,kind,parser,text_layer,source_url,fetched_at,access_state)
                          VALUES (?,?,?,?,?,?,?,?,?,?)''',
                       (item['version_id'],doc_id,item.get('content_hash') or '',item['text'],item.get('body_state') or '',steps.EXTRACT,'原文',item.get('url') or '',jobs.now(),item.get('body_state') or ''))
        publisher_id=''
        if item.get('publisher'):
            publisher_id=_id('pub',item['publisher'],item.get('region_basis') or '')
            jobs.query('INSERT OR IGNORE INTO publishers(publisher_id,name,region,basis,group_name,aliases,verified_at) VALUES (?,?,?,?,?,?,?)',
                       (publisher_id,item['publisher'],item.get('region') or '',item.get('region_basis') or '','','',jobs.now() if item.get('region_basis') else ''))
        jobs.query('''INSERT OR IGNORE INTO source_records(record_id,version_id,publisher_id,language,author,published_at,published_raw,published_tz,updated_at,fetched_at,access,url,body_state)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                   (_id('src',item['version_id']),item['version_id'],publisher_id,item.get('language') or '',item.get('author') or '',
                    item.get('published') or '',item.get('published_raw') or '',item.get('published_tz') or '',item.get('updated') or '',jobs.now(),
                    item.get('body_state') or '',item.get('url') or '',item.get('body_state') or ''))
    for claim in bundle['claims']:
        jobs.query('''INSERT OR IGNORE INTO claims(claim_id,version_id,speaker,claim_type,subject,predicate,object,value,unit,period,scope,method,start,end,quote,extract_config,polarity)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                   (steps.claim_id(claim['version_id'],claim['start'],claim['end'],claim.get('config',steps.EXTRACT)),claim['version_id'],claim.get('speaker') or '',claim.get('claim_type') or '',
                    claim.get('subject') or claim.get('place') or '',claim.get('action') or '',claim.get('quote') or '',claim.get('value') or '',claim.get('unit') or '',
                    claim.get('period') or '',claim.get('scope') or '',claim.get('base') or '',claim['start'],claim['end'],claim['quote'],claim.get('config',steps.EXTRACT),claim.get('polarity') or ''))
    for fact in bundle['facts']:
        jobs.query('''INSERT OR IGNORE INTO canonical_facts(fact_id,proposition,metric,unit,period,scope,status,first_seen,last_seen)
                      VALUES (?,?,?,?,?,?,?,?,?)''',
                   (fact['fact_id'],fact['proposition'],fact.get('metric') or fact.get('action') or '',fact.get('unit') or '',fact.get('period') or '',
                    fact.get('scope') or '',fact.get('status') or '',jobs.now(),jobs.now()))
        jobs.query('UPDATE canonical_facts SET last_seen=?,status=? WHERE fact_id=?',(jobs.now(),fact.get('status') or '',fact['fact_id']))
    for support in bundle['supports']:
        claim=support['claim']
        jobs.query('INSERT OR IGNORE INTO fact_support(fact_id,claim_id,role,chain_id,quote,start,end,reason) VALUES (?,?,?,?,?,?,?,?)',
                   (support['fact_id'],support['support_id'],support.get('role') or '支持',claim.get('chain') or '',claim.get('quote') or '',claim.get('start') or 0,claim.get('end') or 0,'原文定位'))
    for edge in bundle['source_edges']:
        jobs.query('INSERT OR IGNORE INTO source_edges(edge_id,from_version,to_version,kind,evidence,judgment,revoked) VALUES (?,?,?,?,?,?,?)',
                   (edge['edge_id'],edge['from_version'],edge['to_version'],edge['kind'],edge.get('evidence',''),edge.get('judgment') or '自动',edge.get('revoked') or 0))
    for edge in bundle['fact_edges']:
        jobs.query('INSERT OR IGNORE INTO fact_edges(edge_id,from_fact,to_fact,kind,basis,since) VALUES (?,?,?,?,?,?)',
                   (edge['edge_id'],edge['from_fact'],edge['to_fact'],edge['kind'],edge.get('basis') or '',edge.get('since') or ''))
    for event in bundle['events']:
        jobs.query('INSERT OR IGNORE INTO news_events(event_id,subject,place,action,period,parent_id,note) VALUES (?,?,?,?,?,?,?)',
                   (event['event_id'],'',event['place'],event['action'],event['period'],'','自动归并'))
    members=dict(bundle,partial=partial,elapsed_ms=elapsed_ms,cache_hits=cache_hits,extract_misses=extract_misses,model_calls=model_calls,created=jobs.now())
    jobs.query('''INSERT INTO search_snapshots(snapshot_id,search_id,scope_hash,channels,watermark,members,rank_reason,created)
                  VALUES (?,?,?,?,?,?,?,?)''',
               (snapshot_id,search_id,bundle.get('scope_hash') or '',json.dumps(bundle.get('failures') or [],ensure_ascii=False),
                jobs.now(),json.dumps(members,ensure_ascii=False),'相关性、直接证据、独立性',jobs.now()))
    return snapshot_id


def load_snapshot(snapshot_id):
    rows=jobs.query('SELECT * FROM search_snapshots WHERE snapshot_id=?',(snapshot_id,))
    if not rows:return None
    row=rows[0]
    members=json.loads(row['members'] or '{}')
    members['snapshot_id']=snapshot_id
    members['search_id']=row['search_id']
    members['created']=row['created']
    return members


def snapshot_facts(snapshot_id):
    data=load_snapshot(snapshot_id)
    if not data:return None
    facts=[]
    sources=[dict(id=d['version_id'],unread=d.get('unread') if d.get('reading') else None,title=d['title'],publisher=d.get('publisher',''),region=d.get('region','') if d.get('region_basis') else '',
                  language=d.get('language',''),url=d.get('read_url') or d.get('url',''),time=d.get('published',''),
                  count=len({s['fact_id'] for s in data.get('supports',[]) if s['claim']['version_id']==d['version_id']}))
             for d in data.get('versions',[]) if d.get('body_state')=='正文']
    for fact in data.get('facts') or []:
        claims=[s['claim'] for s in fact.get('supports',[])]
        local=bool(claims) and all(c.get('extraction')=='local' for c in claims)
        status=fact.get('status') or ''
        if local:
            warning='原文候选，需结合上下文' if any(c.get('needs_context') for c in claims) else '本地原文候选，待核'
            status=' · '.join(filter(None,(warning,status)))
        facts.append(dict(id=fact['fact_id'],change=fact.get('change',''),text=fact['proposition'],status=status,kind=fact.get('kind') or '事实',
                          local=local,subject=fact.get('subject',''),action=fact.get('action',''),scope=fact.get('scope',''),
                          value=fact.get('value',''),unit=fact.get('unit',''),polarity=fact.get('polarity',''),
                          place=fact.get('place') or '',period=fact.get('period') or '',
                          provenance=fact.get('provenance'),members=len(fact.get('member_ids') or []) or 1,evidence=len(fact.get('supports') or [])))
    return dict(overview=ranking.organize(data),snapshot_id=snapshot_id,as_of=data.get('created') or '',partial=bool(data.get('partial')),
                reading=reading.summary(data.get('versions',[])),recall=data.get('recall'),origins=data.get('origins'),followup=data.get('followup'),sources=sources,queries=data.get('queries',[]),facts=facts,clues=data.get('clues') or [],failures=data.get('failures') or [],gaps=data.get('gaps') or [],
                stats=data.get('stats') or {},edges=data.get('fact_edges') or [],scope_hash=data.get('scope_hash') or '')


def fact_evidence(fact_id,snapshot_id=None):
    if snapshot_id:
        data=load_snapshot(snapshot_id)
        if not data:return None
        docs={v['version_id']:v for v in data['versions']}
        items=[]
        for support in data['supports']:
            if support['fact_id']!=fact_id:continue
            c=support['claim']
            d=docs.get(c['version_id'])
            if not d or d['text'][c['start']:c['end']]!=c['quote']:continue
            context=c.get('context')
            if context and (context['version_id']!=c['version_id'] or d['text'][context['start']:context['end']]!=context['quote']):
                context=None
            items.append(dict(context=context,quantities=c.get('quantities',[]),recalled=c.get('recalled',False),round=d.get('round',1),revisited=d.get('revisited',False),trace=support.get('trace'),parent=c.get('parent_statement',''),span=c.get('span',''),statement=c.get('statement',''),quote=c['quote'],translation=c.get('translation',''),url=d.get('read_url') or d['url'],
                              time=d.get('published',''),role=c.get('role',''),speaker=c.get('speaker',''),
                              language=d.get('language',''),start=c['start'],end=c['end'],title=d.get('title','')))
        return dict(fact_id=fact_id,items=items) if items else None
    rows=jobs.query('''SELECT s.quote,s.start,s.end,s.role,r.url,r.published_raw,r.language,c.speaker,v.text
                       FROM fact_support s JOIN claims c ON c.claim_id=s.claim_id
                       JOIN document_versions v ON v.version_id=c.version_id
                       LEFT JOIN source_records r ON r.version_id=c.version_id
                       WHERE s.fact_id=?''',(fact_id,))
    items=[]
    for row in rows:
        if row['text'][row['start']:row['end']]!=row['quote']:continue
        items.append(dict(quote=row['quote'],translation='',url=row['url'] or '',time=row['published_raw'] or '',
                          role=row['role'] or '',speaker=row['speaker'] or '',language=row['language'] or '',start=row['start'],end=row['end']))
    return dict(fact_id=fact_id,items=items) if items else None


def diff_snapshots(snapshot_id,earlier_id):
    import factlens.search.relate as relate
    left=load_snapshot(earlier_id)
    right=load_snapshot(snapshot_id)
    if left is None or right is None:return None
    changed=relate.changes(left,right)
    changed['snapshot_id']=snapshot_id
    changed['from']=earlier_id
    return changed


def selection_problem(snapshot_id,fact_ids,version_ids,relation_ids):
    data=load_snapshot(snapshot_id)
    if data is None:return 404,None
    known_facts={item['fact_id'] for item in data.get('facts') or []}
    known_versions={item['version_id'] for item in data.get('versions') or []}
    edges={edge['edge_id']:edge for edge in (data.get('fact_edges') or [])+(data.get('source_edges') or [])}
    if any(item not in known_facts for item in fact_ids):return 422,None
    if any(item not in known_versions for item in version_ids):return 422,None
    if any(item not in edges for item in relation_ids):return 422,None
    chosen=set(fact_ids);gaps=[]
    for edge_id in relation_ids:
        edge=edges[edge_id]
        sides=[edge.get('from_fact'),edge.get('to_fact')]
        sides=[item for item in sides if item]
        if len(sides)<2:gaps.append(edge_id)
        chosen.update(sides)
    return 200,dict(fact_ids=sorted(chosen),version_ids=list(version_ids),relation_ids=list(relation_ids),gaps=gaps,snapshot=data)


def save_input(run_id,snapshot_id,selection,scope,budget,key,body_hash):
    input_id=uuid.uuid4().hex
    jobs.query('''INSERT INTO research_inputs(input_id,run_id,snapshot_id,selection,scope,budget,idempotency_key,body_hash,created)
                  VALUES (?,?,?,?,?,?,?,?,?)''',
               (input_id,run_id,snapshot_id,json.dumps(selection,ensure_ascii=False),json.dumps(scope,ensure_ascii=False),budget,key,body_hash,jobs.now()))
    return input_id


def input_for_key(key):
    rows=jobs.query('SELECT * FROM research_inputs WHERE idempotency_key=?',(key,))
    return rows[0] if rows else None


def input_for_run(run_id):
    rows=jobs.query('SELECT * FROM research_inputs WHERE run_id=?',(run_id,))
    return rows[0] if rows else None


def note_evidence(run_id,version_id,claim_id,origin,reason):
    jobs.query('INSERT OR IGNORE INTO research_evidence(run_id,version_id,claim_id,origin,reason,fetched_at) VALUES (?,?,?,?,?,?)',
               (run_id,version_id,claim_id,origin,reason[:180],jobs.now()))


def writeback_report(report_id,saved):
    """Link a paragraph only when the quote is still at the stored offset. Report prose is not a source."""
    if not isinstance(saved,dict):return dict(ok=False,retry=True)
    docs=saved.get('docs') if isinstance(saved.get('docs'),list) else []
    linked=0
    failed=[]
    for index,row in enumerate(saved.get('rows') or []):
        if not isinstance(row,dict):continue
        paragraph=str(row.get('body') or row.get('text') or '')
        for pair in row.get('e') or []:
            if not isinstance(pair,(list,tuple)) or len(pair)<2 or type(pair[0]) is not int:continue
            doc_index,quote=pair[0],str(pair[1])
            if quote==paragraph:
                failed.append(index);continue
            if not 0<=doc_index<len(docs) or not isinstance(docs[doc_index],dict):
                failed.append(index);continue
            text=docs[doc_index].get('text') or ''
            start=text.find(quote)
            if start<0:
                failed.append(index);continue
            version_id=docs[doc_index].get('libraryVersion') or _id('report-doc',docs[doc_index].get('url') or '',text)
            fact_id=_id('linked',quote)
            claim_id=_id('linked-claim',version_id,start,quote)
            jobs.query('INSERT OR IGNORE INTO report_fact_links(report_id,paragraph,fact_id,claim_id,version_id) VALUES (?,?,?,?,?)',
                       (report_id,index,fact_id,claim_id,version_id))
            linked+=1
        if paragraph and not row.get('e'):
            failed.append(index)
            jobs.query('INSERT OR IGNORE INTO fact_revision_candidates(candidate_id,fact_id,evidence_id,relation,reason,status) VALUES (?,?,?,?,?,?)',
                       (_id('wb',report_id,index), '', '', '写回', '段落没有可定位引文', '待重试'))
    return dict(ok=not failed,retry=bool(failed),linked=linked,failed=failed)


def origin_for(run_id):
    row=input_for_run(run_id)
    if not row:return None
    added=jobs.query('SELECT reason,fetched_at FROM research_evidence WHERE run_id=? AND origin=?',(run_id,'补检'))
    search_id=''
    if row['snapshot_id']:
        found=jobs.query('SELECT search_id FROM search_snapshots WHERE snapshot_id=?',(row['snapshot_id'],))
        if found:search_id=found[0]['search_id'] or ''
    return dict(snapshot_id=row['snapshot_id'] or '',search_id=search_id,
                supplements=[dict(reason=item['reason'],at=item['fetched_at']) for item in added],input_id=row['input_id'])


def affected_paragraphs(report_id,saved):
    """Paragraphs whose cited quote is missing from a newer version of the same document."""
    if not isinstance(saved,dict):return []
    rows=saved.get('rows') if isinstance(saved.get('rows'),list) else []
    updates=[]
    seen=set()
    for link in jobs.query('SELECT paragraph,claim_id,version_id FROM report_fact_links WHERE report_id=? ORDER BY paragraph',(report_id,)):
        index=link['paragraph']
        if type(index) is not int or index in seen or not 0<=index<len(rows) or not isinstance(rows[index],dict):continue
        version=jobs.query('SELECT doc_id,text,fetched_at FROM document_versions WHERE version_id=?',(link['version_id'],))
        if not version:continue
        old=version[0]['text'] or ''
        quote=''
        for pair in rows[index].get('e') or []:
            if not isinstance(pair,(list,tuple)) or len(pair)<2 or type(pair[0]) is not int:continue
            text=str(pair[1])
            start=old.find(text)
            if start<0:continue
            if _id('linked-claim',link['version_id'],start,text)==link['claim_id']:
                quote=text
                break
        if not quote:continue
        current=jobs.query('SELECT version_id,text FROM document_versions WHERE doc_id=? ORDER BY fetched_at DESC LIMIT 1',(version[0]['doc_id'],))
        if not current or current[0]['version_id']==link['version_id'] or quote in (current[0]['text'] or ''):continue
        seen.add(index)
        updates.append(dict(paragraph=index,quote=quote[:80],reason='原文已更新，本报告仍保留当时的引文'))
    return updates
