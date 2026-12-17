"""Local evidence library. Original characters stay fixed; search uses a separate token field."""
import hashlib,re,sqlite3
import jobs,research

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
    import studies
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
