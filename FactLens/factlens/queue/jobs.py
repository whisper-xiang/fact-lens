"""Local online research tasks. Pasted documents never enter this queue."""
from pathlib import Path
from contextlib import closing
import hashlib,json,os,sqlite3,threading,time,uuid
from datetime import datetime,timedelta
import factlens.research.report as report
from factlens.config import ROOT

DB=Path(os.environ.get('FACTLENS_DB') or ROOT/'research.sqlite3')
class Cancelled(Exception):pass
class Conflict(Exception):pass

def query(sql,args=()):
    with closing(sqlite3.connect(DB,timeout=10)) as db,db:
        db.row_factory=sqlite3.Row
        return [dict(row) for row in db.execute(sql,args).fetchall()]

def now():return datetime.now().astimezone().isoformat(timespec='seconds')

def later(seconds):return (datetime.now().astimezone()+timedelta(seconds=seconds)).isoformat(timespec='seconds')

def transaction(fn):
    with closing(sqlite3.connect(DB,timeout=10)) as db:
        db.row_factory=sqlite3.Row
        db.execute('BEGIN IMMEDIATE')
        try:
            result=fn(db)
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise

def init(interrupt=True):
    query('PRAGMA journal_mode=WAL')
    query('''CREATE TABLE IF NOT EXISTS research(
        id TEXT PRIMARY KEY,q TEXT NOT NULL,created TEXT,state TEXT,
        stage TEXT,snapshot TEXT,result TEXT,trace TEXT)''')
    names={row['name'] for row in query('PRAGMA table_info(research)')}
    if 'trace' not in names:query('ALTER TABLE research ADD COLUMN trace TEXT')
    if 'parent' not in names:query('ALTER TABLE research ADD COLUMN parent TEXT')
    query('''CREATE TABLE IF NOT EXISTS runs(
        run_id TEXT PRIMARY KEY,parent_run_id TEXT,legacy_id TEXT UNIQUE,topic TEXT,
        status TEXT,basis TEXT,budget_limit INTEGER,budget_used INTEGER,created TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS steps(
        step_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,chapter_id TEXT NOT NULL,stage TEXT NOT NULL,
        revision INTEGER NOT NULL,status TEXT NOT NULL,owner TEXT,lease_until TEXT,attempt INTEGER NOT NULL DEFAULT 0,
        checkpoint TEXT,UNIQUE(run_id,chapter_id,stage,revision))''')
    query('''CREATE TABLE IF NOT EXISTS attempts(
        attempt_id INTEGER PRIMARY KEY,step_id TEXT NOT NULL,attempt INTEGER NOT NULL,request_hash TEXT,
        provider_request_id TEXT,model TEXT,usage TEXT,status TEXT,error_type TEXT,elapsed_ms INTEGER,response TEXT,
        UNIQUE(step_id,request_hash))''')
    query('''CREATE TABLE IF NOT EXISTS charges(
        charge_id INTEGER PRIMARY KEY,task_id TEXT NOT NULL,kind TEXT NOT NULL,step TEXT,
        status TEXT,usage TEXT,elapsed_ms INTEGER,created TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS events(
        run_id TEXT,seq INTEGER,kind TEXT,detail TEXT,created TEXT,PRIMARY KEY(run_id,seq))''')
    query('''CREATE TABLE IF NOT EXISTS idempotency(key TEXT PRIMARY KEY,run_id TEXT,created TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS outlines(key TEXT PRIMARY KEY,body TEXT NOT NULL,created TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS worker_slot(id INTEGER PRIMARY KEY CHECK(id=1),owner TEXT,heartbeat TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS dispatch(
        id TEXT PRIMARY KEY,kind TEXT NOT NULL,payload TEXT,owner TEXT,lease_until TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS controls(key TEXT PRIMARY KEY,value TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS searches(
        search_id TEXT PRIMARY KEY,q TEXT NOT NULL,created TEXT,state TEXT,stage TEXT,scope TEXT,scope_hash TEXT,
        checkpoint TEXT,result TEXT,budget_limit INTEGER,budget_used INTEGER,parent_snapshot TEXT)''')
    query('''CREATE TABLE IF NOT EXISTS search_keys(key TEXT PRIMARY KEY,search_id TEXT NOT NULL,body_hash TEXT NOT NULL,created TEXT)''')
    # A live worker lease keeps its task. Everything else still stops on process start.
    if interrupt:
        query("""UPDATE research SET state='interrupted',stage='服务已重启，未自动重发请求'
                 WHERE state='running' AND id NOT IN (
                   SELECT r.legacy_id FROM runs r JOIN steps s ON s.run_id=r.run_id
                   WHERE r.legacy_id IS NOT NULL AND s.status='running' AND s.lease_until > ?)
                 AND id NOT IN (
                   SELECT id FROM dispatch WHERE owner IS NOT NULL AND lease_until > ?)""",(now(),now()))
    import factlens.library.library as library
    library.ensure()
    import factlens.research.studies as studies
    studies.ensure()

def listing():
    return query("SELECT id,q,created,state,stage FROM research ORDER BY created DESC LIMIT 100")

def summarize(raw):
    if not raw:return None
    try:x=json.loads(raw)
    except Exception:return None
    if not isinstance(x,dict):return None
    docs=x.get('docs') if isinstance(x.get('docs'),list) else []
    questions=[]
    for item in (x.get('questions') or [])[:report.MAX_CHAPTERS]:
        if isinstance(item,dict) and item.get('question'):
            questions.append(dict(question=str(item['question'])[:150],
                alternatives=[str(a)[:80] for a in (item.get('alternatives') or [])[:2] if isinstance(a,str)]))
    gaps=[]
    for rnd in x.get('rounds') or []:
        if isinstance(rnd,dict):gaps.extend(str(g)[:160] for g in (rnd.get('gaps') or []) if isinstance(g,str))
    kinds=('PDF 文本节选','网页正文节选','正文')
    return dict(questions=questions,gaps=gaps[:4],
        queries=[str(q)[:120] for q in (x.get('queries') or []) if isinstance(q,str)][-8:],
        docs=len(docs),read=sum(1 for d in docs if isinstance(d,dict) and (d.get('readUrl') or d.get('kind') in kinds)))

def load_saved(row):
    for raw in (row.get('result'),row.get('snapshot')):
        if not raw:continue
        try:
            saved=json.loads(raw)
        except Exception:continue
        if isinstance(saved,dict):return saved
    return None

def get(uid):
    matches=query('SELECT id,q,created,state,stage,result,trace,snapshot,parent FROM research WHERE id=?',(uid,))
    if not matches:return {'state':'missing'}
    row=matches[0]
    raw_result=row['result']
    row['result']=json.loads(raw_result) if raw_result else None
    raw_trace=row.pop('trace',None)
    raw_snap=row.pop('snapshot',None)
    if row['state'] in ('running','error','interrupted','partial','cancelled'):
        try:row['trace']=json.loads(raw_trace or '[]')
        except Exception:row['trace']=[]
        if not isinstance(row['trace'],list):row['trace']=[]
        if row['state']=='running':row['brief']=summarize(raw_snap)
    if row['state']!='running':
        saved=row['result'] if isinstance(row['result'],dict) else None
        target=uid
        if saved is None and raw_snap:
            try:
                parsed=json.loads(raw_snap)
                if isinstance(parsed,dict):saved=parsed
            except Exception:pass
        if saved is None and row.get('parent'):
            parents=query('SELECT result,snapshot FROM research WHERE id=?',(row['parent'],))
            if parents:
                saved=load_saved(parents[0])
                target=row['parent']
        resume=report.resume_offer(saved) if isinstance(saved,dict) and row['state'] in ('interrupted','error','partial','cancelled') and not row.get('result') else None
        offer=None if resume else report.review_budget(saved) if isinstance(saved,dict) else None
        if resume:
            resume['target']=uid
            row['resumeOffer']=resume
        elif offer:
            offer['target']=target
            linked=query('SELECT budget_limit,budget_used,status FROM runs WHERE legacy_id=?',(uid,))
            if linked and target==uid:
                offer['limit']=linked[0]['budget_limit']
                offer['spent']=linked[0]['budget_used']
                offer['remaining']=linked[0]['budget_limit']-linked[0]['budget_used']
                offer['runStatus']=linked[0]['status']
            elif target!=uid:
                offer['note']='上次复审结果未知，没有自动重发。'+offer['note']
            row['reviewOffer']=offer
    result=row.get('result')
    if row['state']=='done' and isinstance(result,dict):
        import factlens.library.library as library
        if not query('SELECT 1 FROM run_sources WHERE run_id=? LIMIT 1',(uid,)):
            library.ingest(uid,result)
        counts=library.summary(uid)
        if any(counts.values()):row['outcomes']=counts
    return row

def progress(uid):
    """Status for the progress page. The saved manuscript stays on the classic report route."""
    row=get(uid)
    if row.get('state')=='missing':return row
    result=row.get('result') if isinstance(row.get('result'),dict) else None
    linked=query('SELECT run_id,status,budget_limit,budget_used,basis FROM runs WHERE legacy_id=?',(uid,))
    budget=None
    checkpoints=[]
    if linked:
        item=linked[0]
        limit,spent=item['budget_limit'],item['budget_used']
        budget=dict(limit=limit,spent=spent,remaining=None if limit is None or spent is None else limit-spent,
                    status=item['status'],basis=item['basis'])
        order={'reader':0,'verify':1,'appendix':2}
        found=query('SELECT stage,status FROM steps WHERE run_id=?',(item['run_id'],))
        checkpoints=[dict(stage=step['stage'],status=step['status']) for step in sorted(found,key=lambda step:order.get(step['stage'],9)) if step['stage'] in order]
    steps=[]
    stored=query('SELECT trace FROM research WHERE id=?',(uid,))
    try:trace=json.loads((stored[0]['trace'] if stored else None) or '[]')
    except Exception:trace=[]
    if not isinstance(trace,list):trace=[]
    for step in trace:
        if isinstance(step,dict) and isinstance(step.get('text'),str):
            steps.append(dict(at=str(step.get('at') or '')[:40],text=step['text'][:200]))
    actions=[]
    if row['state']=='running':actions.append('cancel')
    if row.get('resumeOffer'):actions.append('resume')
    elif row.get('reviewOffer'):actions.append('rereview')
    if result:actions.append('openReport')
    return dict(id=row['id'],q=row.get('q') or '',created=row.get('created') or '',state=row['state'],
                stage=row.get('stage') or '',parent=row.get('parent'),steps=steps,brief=row.get('brief'),
                repairOffer=report.repair_budget(result) if row['state']=='done' else None,
                reviewOffer=row.get('reviewOffer'),resumeOffer=row.get('resumeOffer'),outcomes=row.get('outcomes'),budget=budget,
                cost=cost_summary(uid),checkpoints=checkpoints,actions=actions,reportReady=bool(result))

def _citations(row):
    found=[]
    for pair in row.get('e') or []:
        if isinstance(pair,(list,tuple)) and len(pair)>=2 and type(pair[0]) is int:
            found.append((pair[0],str(pair[1])))
    return found

def report_view(uid):
    """Reading copy of a finished report. Cited quotes only; unused document text stays out."""
    row=get(uid)
    if row.get('state')=='missing':return row
    result=row.get('result') if isinstance(row.get('result'),dict) else None
    if not result:return dict(id=row.get('id') or uid,state=row.get('state'),ready=False)
    docs=result.get('docs') if isinstance(result.get('docs'),list) else []
    saved_rows=[item for item in (result.get('rows') or []) if isinstance(item,dict)]
    import factlens.library.library as library
    locations=library.locations(uid)
    def reference(index,quote):
        return dict(index=index,quote=quote,**locations.get((index,quote),{}))
    by_text,cited,first_quote={},set(),{}
    for item in saved_rows:
        pairs=_citations(item)
        text=str(item.get('body') or item.get('text') or '')
        if text and text not in by_text:by_text[text]=pairs
        for index,quote in pairs:
            cited.add(index)
            first_quote.setdefault(index,quote)
    intro=next((item.get('body') for item in saved_rows if item.get('part')=='intro'),None)
    chapters=[]
    raw=result.get('chapters') if isinstance(result.get('chapters'),list) else []
    for block in raw:
        if not isinstance(block,(list,tuple)) or len(block)<2:continue
        paragraphs=[]
        for para in block[1] if isinstance(block[1],list) else []:
            if isinstance(para,(list,tuple)) and para:
                text,cites=str(para[0] or ''),[i for i in (para[1] if len(para)>1 and isinstance(para[1],list) else []) if type(i) is int]
            elif isinstance(para,str):
                text,cites=para,[]
            else:continue
            known=by_text.get(text,[])
            if not cites:cites=list(dict.fromkeys(index for index,_quote in known))
            evidence=[]
            for index in cites:
                if index<0:continue
                refs=[reference(index,q) for q in dict.fromkeys(q for i,q in known if i==index)]
                item=refs[0] if refs else reference(index,'')
                if len(refs)>1:item['more']=refs[1:]
                evidence.append(item)
            cited.update(item['index'] for item in evidence)
            paragraphs.append(dict(text=text,evidence=evidence))
        if paragraphs:chapters.append(dict(title=str(block[0])[:80],paragraphs=paragraphs))
    if not chapters and saved_rows:
        paragraphs=[]
        for item in saved_rows:
            text=str(item.get('body') or item.get('text') or '')
            if not text:continue
            pairs=_citations(item)
            paragraphs.append(dict(text=text,evidence=[reference(index,quote) for index,quote in pairs]))
            cited.update(index for index,_quote in pairs)
        if paragraphs:chapters.append(dict(title='正文',paragraphs=paragraphs))
    sources=[]
    for index in sorted(cited):
        if index<0 or index>=len(docs) or not isinstance(docs[index],dict):continue
        doc=docs[index]
        url=str(doc.get('url') or '')
        if not url.startswith(('http://','https://')):url=''
        sources.append(dict(index=index,title=str(doc.get('title') or '未命名')[:200],url=url[:500],
                            libraryVersion=doc.get('libraryVersion'),kind=str(doc.get('kind') or '')[:40],quote=first_quote.get(index,'')))
    compare=None
    parent=row.get('parent')
    if parent:
        previous=get(parent).get('result')
        if isinstance(previous,dict):compare=report.revision_diff(previous,result)
    review=result.get('readerCheck') if isinstance(result.get('readerCheck'),dict) else {}
    gaps=[]
    appendices=result.get('appendices') if isinstance(result.get('appendices'),dict) else {}
    for gap in (appendices.get('gaps') or [])[:8]:
        if isinstance(gap,dict):
            cells=[str(cell) for cell in (gap.get('cells') or []) if isinstance(cell,str)]
            if cells:gaps.append('　'.join(cells)[:160])
        elif isinstance(gap,str):gaps.append(gap[:160])
    fact_summary=[]
    for section in result.get('sourceDrafts') or []:
        if not isinstance(section,dict):continue
        fact_summary.append(dict(title=section.get('title'),count=len(section.get('facts') or []),
                                 rejected=section.get('factDiagnostics') or {}))
    facts=[]
    for f in result.get('facts') or []:
        if not isinstance(f,dict):continue
        fact_sources=[]
        for src in f.get('sources') or []:
            if not isinstance(src,dict):continue
            i,offset,quote=src.get('doc'),src.get('offset'),src.get('quote')
            if type(i)!=int or not 0<=i<len(docs) or not isinstance(quote,str) or not quote:continue
            doc=docs[i]
            if type(offset)!=int or offset<0 or doc.get('text','')[offset:offset+len(quote)]!=quote:continue
            fact_sources.append(dict(doc=i,offset=offset,quote=quote,title=doc.get('title'),kind=doc.get('kind')))
        if fact_sources:facts.append(dict(claim=f.get('claim'),origin=f.get('origin'),sources=fact_sources))
    return dict(id=row['id'],q=str(result.get('q') or row.get('q') or '')[:200],created=row.get('created') or '',
                state=row['state'],ready=bool(chapters),edition=str(result.get('edition') or '')[:80],
                planned=[dict(title=t.get('title'),missing=t.get('missing') if t.get('chapter') is None else '')
                         for t in result.get('questions') or [] if isinstance(t,dict) and t.get('title')] if result.get('formatVersion') else [],
                intro=intro,claims=[dict(text=r.get('text'),type=r.get('type'),verdict=r.get('verdict'),
                    evidence=[reference(i,q) for i,q in _citations(r)]) for r in saved_rows],
                reportTitle=result.get('reportTitle'),prewrite=result.get('prewrite'),libraryStats=result.get('libraryStats'),
                appendices=appendices,example=result.get('example'),quality=result.get('quality'),
                stats=result.get('stats'),facts=facts,factSummary=fact_summary,
                chapters=chapters,sources=sources,gaps=gaps,compare=compare,parent=parent,
                review=dict(completed=bool(review.get('completed')),
                            issues=[str(item)[:160] for item in (review.get('issues') or []) if isinstance(item,str)][:6]),
                outcomes=row.get('outcomes'),origin=library.origin_for(uid),cost=cost_summary(uid),
                updates=library.affected_paragraphs(uid,result))

def events_after(uid,after):
    try:seq=int(after)
    except (TypeError,ValueError):seq=0
    if seq<0:seq=0
    if not query('SELECT id FROM research WHERE id=?',(uid,)):return None
    linked=query('SELECT run_id FROM runs WHERE legacy_id=?',(uid,))
    if not linked:return []
    return query('SELECT seq,kind,detail,created FROM events WHERE run_id=? AND seq>? ORDER BY seq',(linked[0]['run_id'],seq))

def save(uid,x):
    updated=query("UPDATE research SET state='done',stage='研究完成',snapshot=NULL,result=? WHERE id=? AND state='running' RETURNING id",
          (json.dumps(x,ensure_ascii=False),uid))
    if updated:
        import factlens.library.library as library
        library.ingest(uid,x)
        import factlens.flags as flags
        if flags.on('writeback'):library.writeback_report(uid,x)
        for vid,card in x.get('preCards',{}).items():
            query('INSERT OR IGNORE INTO study_cards VALUES (?,?,?)',(vid,json.dumps(card,ensure_ascii=False),now()))

def mark(uid,stage):
    rows=query("SELECT trace FROM research WHERE id=? AND state='running'",(uid,))
    if not rows:raise Cancelled()
    try:trace=json.loads(rows[0]['trace'] or '[]')
    except Exception:trace=[]
    if not isinstance(trace,list):trace=[]
    if not trace or trace[-1].get('text')!=stage:
        trace.append(dict(at=datetime.now().astimezone().isoformat(timespec='seconds'),text=stage))
        trace=trace[-40:]
    if not query("UPDATE research SET stage=?,trace=? WHERE id=? AND state='running' RETURNING id",
                 (stage,json.dumps(trace,ensure_ascii=False),uid)):
        raise Cancelled()

def remember(uid,x):
    """Keep the latest chapter even when the user has just cancelled."""
    query("UPDATE research SET snapshot=? WHERE id=? AND state IN ('running','cancelled')",(json.dumps(x,ensure_ascii=False),uid))

def cancel(uid):
    """Stop work that has not started. A request already in flight may still write back."""
    def tx(db):
        row=db.execute('SELECT id,state,trace FROM research WHERE id=?',(uid,)).fetchone()
        if not row:return {'state':'missing'}
        if row['state']=='cancelled':return dict(id=uid,state='cancelled',duplicate=True)
        if row['state']!='running':return {'state':'unavailable'}
        try:trace=json.loads(row['trace'] or '[]')
        except Exception:trace=[]
        if not isinstance(trace,list):trace=[]
        trace.append(dict(at=now(),text='已取消'))
        trace=trace[-40:]
        db.execute("""UPDATE research SET state='cancelled',stage='已取消，未继续后续步骤',trace=?
                      WHERE id=? AND state='running'""",(json.dumps(trace,ensure_ascii=False),uid))
        db.execute("""UPDATE steps SET status='skipped' WHERE status='queued' AND run_id IN (
                        SELECT run_id FROM runs WHERE legacy_id=?)""",(uid,))
        runs=db.execute("SELECT run_id FROM runs WHERE legacy_id=? AND status NOT IN ('succeeded','cancelled')",(uid,)).fetchall()
        db.execute("""UPDATE runs SET status='cancelled' WHERE legacy_id=? AND status NOT IN ('succeeded','cancelled')""",(uid,))
        for run in runs:
            seq=db.execute('SELECT COALESCE(MAX(seq),0)+1 AS n FROM events WHERE run_id=?',(run['run_id'],)).fetchone()['n']
            db.execute('INSERT INTO events(run_id,seq,kind,detail,created) VALUES (?,?,?,?,?)',
                       (run['run_id'],seq,'cancelled','已取消，未继续后续步骤',now()))
        return dict(id=uid,state='cancelled',duplicate=False)
    return transaction(tx)

def note_charge(task_id,kind,info):
    """Record token use for one task. The prompt, material and key stay out."""
    usage=info.get('usage') if isinstance(info.get('usage'),dict) else {}
    kept={key:usage[key] for key in ('input_tokens','output_tokens','total_tokens','prompt_tokens','completion_tokens') if isinstance(usage.get(key),int)}
    sql='''INSERT INTO charges(task_id,kind,step,status,usage,elapsed_ms,created) VALUES (?,?,?,?,?,?,?)'''
    args=(task_id,kind,str(info.get('step') or '')[:40],str(info.get('status') or '')[:20],
          json.dumps(kept,ensure_ascii=False),int(info.get('elapsed_ms') or 0),now())
    for attempt in range(8):
        try:
            query(sql,args)
            return
        except sqlite3.OperationalError:
            if attempt==7:raise
            time.sleep(0.4)

def cost_summary(task_id):
    rows=query('SELECT status,usage,elapsed_ms FROM charges WHERE task_id=?',(task_id,))
    totals={'input_tokens':0,'output_tokens':0}
    for row in rows:
        try:usage=json.loads(row['usage'] or '{}')
        except Exception:usage={}
        for key in totals:
            if isinstance(usage.get(key),int):totals[key]+=usage[key]
    return dict(requests=len(rows),failed=sum(row['status'] not in ('ok','incomplete') for row in rows),
                elapsed_ms=sum(row['elapsed_ms'] or 0 for row in rows),**totals)

def _charge(task_id,kind):
    import factlens.model.ark as ark
    def remember(info):
        try:note_charge(task_id,kind,info)
        except Exception:pass
    return ark.use(ark.Hooks(step=kind,on_response=remember))

def _uncharge(token):
    import factlens.model.ark as ark
    if token is not None:ark.reset(token)

def execute(uid,q,search,fixed=None,chapter_ids=None):
    def notify(stage):mark(uid,stage)
    token=_charge(uid,'research')
    try:
        x=report.run(q,search,notify,lambda item:remember(uid,item),fixed,chapter_ids,use_library=True)
        x['time']=datetime.now().astimezone().isoformat()
        save(uid,x)
    except Cancelled:pass
    except Exception:
        query("UPDATE research SET state='error',stage='研究中断，未自动重试' WHERE id=? AND state='running'",(uid,))
    finally:_uncharge(token)

def _resume(uid,search):
    rows=query('SELECT snapshot FROM research WHERE id=? AND state=?',(uid,'running'))
    if not rows:return
    try:saved=json.loads(rows[0]['snapshot'] or '{}')
    except Exception:saved={}
    def notify(stage):mark(uid,stage)
    token=_charge(uid,'research')
    try:
        x=report.continue_research(saved,search,notify,lambda item:remember(uid,item))
        x['time']=datetime.now().astimezone().isoformat()
        save(uid,x)
    except Cancelled:pass
    except Exception:
        query("UPDATE research SET state='error',stage='继续研究未完成，未自动重试' WHERE id=? AND state='running'",(uid,))
    finally:_uncharge(token)

def resume(uid,key,search):
    """Continue the same research. A restart never calls this by itself."""
    key=(key or '').strip()
    if not key or len(key)>80:raise ValueError('缺少 Idempotency-Key')
    def tx(db):
        found=db.execute('SELECT run_id FROM idempotency WHERE key=?',(key,)).fetchone()
        if found:
            row=db.execute('SELECT id,state FROM research WHERE id=?',(found['run_id'],)).fetchone()
            if row:return dict(id=row['id'],state=row['state'],duplicate=True)
        row=db.execute('SELECT id,state,snapshot,result FROM research WHERE id=?',(uid,)).fetchone()
        if not row:return {'state':'missing'}
        if row['state']=='running' or row['result']:return {'state':'busy' if row['state']=='running' else 'unavailable'}
        if db.execute("SELECT id FROM research WHERE state='running'").fetchone():return {'state':'busy'}
        try:saved=json.loads(row['snapshot'] or '')
        except Exception:saved=None
        linked=db.execute('SELECT input_id FROM research_inputs WHERE run_id=?',(uid,)).fetchone()
        if not linked and not report.resume_offer(saved):return {'state':'unavailable'}
        changed=db.execute("""UPDATE research SET state='running',stage='从断点继续'
            WHERE id=? AND state IN ('interrupted','error','partial','cancelled') RETURNING id""",(uid,)).fetchone()
        if not changed:return {'state':'busy'}
        db.execute('INSERT INTO idempotency(key,run_id,created) VALUES (?,?,?)',(key,uid,now()))
        db.execute('INSERT INTO dispatch(id,kind,payload) VALUES (?,?,?)',(uid,'from_snapshot' if linked else 'resume','{}'))
        return dict(id=uid,state='running',duplicate=False)
    result=transaction(tx)
    return result

def draft_outline(q,key):
    """Plan once per key. A repeated request returns the same chapter ids."""
    key=(key or '').strip()
    if not key or len(key)>80:raise ValueError('缺少 Idempotency-Key')
    q=(q or '').strip()[:200]
    if not q:raise ValueError('请补充主题')
    def read(db):
        row=db.execute('SELECT body FROM outlines WHERE key=?',(key,)).fetchone()
        if not row:return None
        body=json.loads(row['body'])
        body['duplicate']=True
        return body
    cached=transaction(read)
    if cached:return cached
    plan=report.outline(q)
    chapters=[dict(id=uuid.uuid4().hex,title=item['title']) for item in plan['questions']]
    body=dict(q=q,title=plan.get('reportTitle') or q,thread=plan.get('thread') or '',warning=plan.get('warning') or '',chapters=chapters,duplicate=False)
    def save(db):
        row=db.execute('SELECT body FROM outlines WHERE key=?',(key,)).fetchone()
        if row:
            kept=json.loads(row['body'])
            kept['duplicate']=True
            return kept
        db.execute('INSERT INTO outlines(key,body,created) VALUES (?,?,?)',(key,json.dumps(body,ensure_ascii=False),now()))
        return body
    return transaction(save)

def start(q,key,search,fixed=None):
    """Create one research for a repeated submit. The same key never starts a second run."""
    key=(key or '').strip()
    if not key or len(key)>80:raise ValueError('缺少 Idempotency-Key')
    titles,ids=report.parse_chapters(fixed)
    fixed=titles
    def tx(db):
        found=db.execute('SELECT run_id FROM idempotency WHERE key=?',(key,)).fetchone()
        if found:
            row=db.execute('SELECT id,state FROM research WHERE id=?',(found['run_id'],)).fetchone()
            if row:return dict(id=row['id'],state=row['state'],duplicate=True)
        if db.execute("SELECT id FROM research WHERE state='running'").fetchone():return {'state':'busy'}
        uid=uuid.uuid4().hex
        stamp=now()
        db.execute('''INSERT INTO research(id,q,created,state,stage,trace) VALUES (?,?,?,?,?,?)''',
                   (uid,q,stamp,'running','准备研究',json.dumps([dict(at=stamp,text='准备研究')],ensure_ascii=False)))
        db.execute('INSERT INTO idempotency(key,run_id,created) VALUES (?,?,?)',(key,uid,stamp))
        db.execute('INSERT INTO dispatch(id,kind,payload) VALUES (?,?,?)',
                   (uid,'research',json.dumps(dict(titles=fixed,ids=ids),ensure_ascii=False)))
        return dict(id=uid,state='running',duplicate=False)
    return transaction(tx)

def submit(q,search,fixed=None):
    fixed=report.validate_outline(fixed)
    uid=uuid.uuid4().hex
    stamp=now()
    def tx(db):
        row=db.execute("""INSERT INTO research(id,q,created,state,stage,trace)
            SELECT ?,?,?,'running','准备研究',? WHERE NOT EXISTS(SELECT 1 FROM research WHERE state='running') RETURNING id""",
            (uid,q,stamp,json.dumps([dict(at=stamp,text='准备研究')],ensure_ascii=False))).fetchone()
        if not row:return None
        db.execute('INSERT INTO dispatch(id,kind,payload) VALUES (?,?,?)',
                   (uid,'research',json.dumps(dict(titles=fixed,ids=None),ensure_ascii=False)))
        return uid
    if not transaction(tx):return {'state':'busy'}
    return dict(id=uid,state='running')

def remove(uid):
    query("DELETE FROM research WHERE id=?",(uid,))
    return {'ok':True}

def submit_review(parent_id,key,repair=False,paragraphs=None):
    key=(key or '').strip()
    if not key or len(key)>80:raise ValueError('缺少 Idempotency-Key')
    parents=query('SELECT id,q,state,result,snapshot FROM research WHERE id=?',(parent_id,))
    if not parents:return {'state':'missing'}
    parent=parents[0]
    saved=load_saved(parent)
    if paragraphs is not None:
        if not isinstance(paragraphs,list) or not all(type(item) is int for item in paragraphs):return {'state':'rejected'}
        import factlens.library.library as library
        affected={item['paragraph'] for item in library.affected_paragraphs(parent_id,saved)}
        if not paragraphs or any(item not in affected for item in paragraphs):return {'state':'rejected'}
    preview=report.repair_budget(saved) if repair else report.review_budget(saved) if saved else None
    if repair and parent['state']!='done':return {'state':'unavailable'}
    if not preview:return {'state':'unavailable'}
    def tx(db):
        found=db.execute('SELECT run_id FROM idempotency WHERE key=?',(key,)).fetchone()
        if found:
            row=db.execute('SELECT legacy_id,status,basis FROM runs WHERE run_id=?',(found['run_id'],)).fetchone()
            return dict(id=row['legacy_id'],run_id=found['run_id'],state=row['status'],basis=row['basis'],duplicate=True)
        if db.execute("SELECT id FROM research WHERE state='running'").fetchone():
            return {'state':'busy'}
        uid=uuid.uuid4().hex
        run_id=uuid.uuid4().hex
        stamp=now()
        limit=preview['estimate']['total']
        label='准备补写缺章' if repair else '准备复审'
        first='facts:'+str(preview['indices'][0]) if repair else 'reader'
        scope=json.dumps(dict(reviewParagraphs=list(paragraphs)),ensure_ascii=False) if paragraphs is not None else None
        db.execute('''INSERT INTO research(id,q,created,state,stage,trace,parent,snapshot) VALUES (?,?,?,?,?,?,?,?)''',
                   (uid,parent['q'],stamp,'running',label,json.dumps([dict(at=stamp,text=label)],ensure_ascii=False),parent_id,scope))
        db.execute('''INSERT INTO runs(run_id,parent_run_id,legacy_id,topic,status,basis,budget_limit,budget_used,created)
                      VALUES (?,?,?,?,?,?,?,?,?)''',
                   (run_id,parent_id,uid,parent['q'],'queued',preview['basis'],limit,0,stamp))
        db.execute('''INSERT INTO steps(step_id,run_id,chapter_id,stage,revision,status,attempt)
                      VALUES (?,?,?,?,?,?,0)''',(uuid.uuid4().hex,run_id,'all',first,1,'queued'))
        db.execute('INSERT INTO idempotency(key,run_id,created) VALUES (?,?,?)',(key,run_id,stamp))
        db.execute('INSERT INTO events(run_id,seq,kind,detail,created) VALUES (?,?,?,?,?)',
                   (run_id,1,'queued',label if repair else '仅重做审稿',stamp))
        return dict(id=uid,run_id=run_id,state='queued',basis=preview['basis'],duplicate=False)
    return transaction(tx)

def paused():
    rows=query('SELECT value FROM controls WHERE key=?',('dispatch_paused',))
    return bool(rows) and rows[0]['value']=='1'

def set_paused(flag):
    query('''INSERT INTO controls(key,value) VALUES ('dispatch_paused',?)
             ON CONFLICT(key) DO UPDATE SET value=excluded.value''',('1' if flag else '0',))

def _scope_hash(body):
    import factlens.search.steps as steps
    return steps.plan(body) and __import__('factlens.search.relate', fromlist=['_scope_hash'])._scope_hash(body)

def list_searches():
    return query('SELECT search_id AS id,q,created,state,stage FROM searches ORDER BY created DESC LIMIT 100')

def search_view(search_id):
    rows=query('SELECT * FROM searches WHERE search_id=?',(search_id,))
    if not rows:return None
    row=rows[0]
    result=json.loads(row['result'] or '{}')
    logs=query('SELECT status,hits FROM channel_log WHERE search_id=?',(search_id,))
    return dict(id=row['search_id'],q=row['q'],created=row['created'],state=row['state'],stage=row['stage'],
                snapshot_id=result.get('snapshot_id') or '',budget=dict(limit=row['budget_limit'],spent=row['budget_used']),
                cost=cost_summary(search_id),channels=dict(requests=len(logs),hits=sum(item['hits'] or 0 for item in logs),
                failed=sum(item['status'] not in ('ok','成功','候选不足','仅重复','无相关结果','无结果','无候选') for item in logs)),parent_snapshot=row['parent_snapshot'] or '')

def start_search(body,key):
    key=(key or '').strip()
    if not key or len(key)>80:raise ValueError('缺少 Idempotency-Key')
    q=(body.get('q') or '').strip()[:200]
    if not q:raise ValueError('请补充主题')
    import factlens.search.news as news
    news.window(body)
    if not 0<=int(body.get('max_model_requests') or 0)<=12:raise ValueError('搜索模型请求上限应在 0 到 12 之间')
    if body.get('origin_snapshot') and body.get('reread_snapshot'):raise ValueError('请选择一种复核方式')
    parent=body.get('reread_snapshot') or body.get('origin_snapshot')
    if parent:
        import factlens.library.library as library
        base=library.load_snapshot(parent) if isinstance(parent,str) else None
        if not base or base.get('partial') or not base.get('queries') or base['queries'][0]!=q or body.get('materials'):
            raise ValueError('需要完整的联网搜索快照')
    digest=hashlib.sha256(json.dumps(body,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()
    scope_hash=base['scope_hash'] if parent else _scope_hash(body)
    def tx(db):
        found=db.execute('SELECT search_id,body_hash FROM search_keys WHERE key=?',(key,)).fetchone()
        if found:
            if found['body_hash']!=digest:raise Conflict()
            row=db.execute('SELECT state FROM searches WHERE search_id=?',(found['search_id'],)).fetchone()
            return dict(id=found['search_id'],state=row['state'] if row else 'missing',duplicate=True)
        search_id=uuid.uuid4().hex
        stamp=now()
        limit=int(body.get('max_model_requests') or 0)
        db.execute('''INSERT INTO searches(search_id,q,created,state,stage,scope,scope_hash,checkpoint,budget_limit,budget_used)
                      VALUES (?,?,?,?,?,?,?,?,?,0)''',
                   (search_id,q,stamp,'running','准备搜索',json.dumps(dict(body,q=q),ensure_ascii=False),scope_hash,'{}',limit))
        if parent:db.execute('UPDATE searches SET parent_snapshot=? WHERE search_id=?',(parent,search_id))
        db.execute('INSERT INTO search_keys(key,search_id,body_hash,created) VALUES (?,?,?,?)',(key,search_id,digest,stamp))
        db.execute('INSERT INTO dispatch(id,kind,payload) VALUES (?,?,?)',(search_id,'fact_search','{}'))
        return dict(id=search_id,state='running',duplicate=False)
    return transaction(tx)

def cancel_search(search_id):
    def tx(db):
        row=db.execute('SELECT state FROM searches WHERE search_id=?',(search_id,)).fetchone()
        if not row:return {'state':'missing'}
        if row['state']=='cancelled':return dict(id=search_id,state='cancelled',duplicate=True)
        if row['state']!='running':return {'state':'unavailable'}
        db.execute("UPDATE searches SET state='cancelled',stage='已取消，未继续检索' WHERE search_id=? AND state='running'",(search_id,))
        return dict(id=search_id,state='cancelled',duplicate=False)
    return transaction(tx)

def resume_search(search_id,key):
    key=(key or '').strip()
    if not key or len(key)>80:raise ValueError('缺少 Idempotency-Key')
    def tx(db):
        found=db.execute('SELECT search_id,body_hash FROM search_keys WHERE key=?',(key,)).fetchone()
        if found:return dict(id=found['search_id'],state='running',duplicate=True)
        row=db.execute('SELECT state,checkpoint FROM searches WHERE search_id=?',(search_id,)).fetchone()
        if not row:return {'state':'missing'}
        if row['state']=='running':return {'state':'busy'}
        if row['state'] not in ('cancelled','interrupted','error'):return {'state':'unavailable'}
        db.execute("UPDATE searches SET state='running',stage='从断点继续' WHERE search_id=?",(search_id,))
        db.execute('INSERT INTO search_keys(key,search_id,body_hash,created) VALUES (?,?,?,?)',(key,search_id,'resume',now()))
        db.execute('''INSERT INTO dispatch(id,kind,payload) VALUES (?,?,?)
                      ON CONFLICT(id) DO UPDATE SET kind='fact_search',owner=NULL,lease_until=NULL,payload=excluded.payload''',
                   (search_id,'fact_search','{}'))
        return dict(id=search_id,state='running',duplicate=False)
    return transaction(tx)

def refresh_search(search_id,extra=None):
    rows=query('SELECT * FROM searches WHERE search_id=?',(search_id,))
    if not rows:return {'state':'missing'}
    row=rows[0]
    scope=json.loads(row['scope'] or '{}')
    if extra:scope['materials']=list(scope.get('materials') or [])+list(extra)
    result=json.loads(row['result'] or '{}')
    query('''UPDATE searches SET state='running',stage='增量刷新',scope=?,checkpoint=?,parent_snapshot=? WHERE search_id=?''',
          (json.dumps(scope,ensure_ascii=False),'{}',result.get('snapshot_id') or row['parent_snapshot'] or '',search_id))
    query('''INSERT INTO dispatch(id,kind,payload) VALUES (?,?,?)
             ON CONFLICT(id) DO UPDATE SET kind='fact_search',owner=NULL,lease_until=NULL,payload=excluded.payload''',
          (search_id,'fact_search','{}'))
    return dict(id=search_id,state='running',parent_snapshot=result.get('snapshot_id') or '')

def start_from_snapshot(body,key):
    import factlens.library.library as library
    key=(key or '').strip()
    if not key or len(key)>80:raise ValueError('缺少 Idempotency-Key')
    snapshot_id=str(body.get('snapshot_id') or '')
    fact_ids=list(body.get('fact_ids') or [])
    version_ids=list(body.get('document_version_ids') or [])
    relation_ids=list(body.get('relation_ids') or [])
    if not fact_ids and not version_ids and not relation_ids:raise ValueError('至少选择一项')
    code,chosen=library.selection_problem(snapshot_id,fact_ids,version_ids,relation_ids)
    if code!=200:return {'state':'missing' if code==404 else 'invalid','code':code}
    digest=hashlib.sha256(json.dumps(body,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()
    previous=library.input_for_key(key)
    if previous:
        if previous['body_hash']!=digest:raise Conflict()
        return dict(id=previous['run_id'],state='running',duplicate=True)
    allow=bool(body.get('allow_supplement'))
    limit=int(body.get('max_model_requests') or 0)
    needed=4 if allow else 2
    if limit<needed:
        return dict(state='budget',needed=needed,hint='减少补检或提高请求上限')
    question=(body.get('question') or chosen['snapshot'].get('facts',[{}])[0].get('proposition') or '已选材料').strip()[:200]
    docs=[]
    chosen_facts=set(chosen['fact_ids'])
    versions=chosen['snapshot'].get('versions') or []
    for version in versions:
        used=version['version_id'] in chosen['version_ids'] or any(item['fact_id'] in chosen_facts and item['claim']['version_id']==version['version_id'] for item in chosen['snapshot'].get('supports') or [])
        if not used or not version.get('text'):continue
        docs.append(dict(title=version.get('title') or '材料',url=version.get('url') or '',text=version['text'],kind='正文',libraryVersion=version['version_id']))
    material=dict(q=question,docs=docs,questions=[dict(question=question,title=question[:40] or '已选问题',need='核对已选证据',terms=[],alternatives=[])],
                  gatherDone=True,allowSupplement=allow,notes=['来自事实快照'],rows=[])
    def tx(db):
        again=db.execute('SELECT run_id,body_hash FROM research_inputs WHERE idempotency_key=?',(key,)).fetchone()
        if again:
            if again['body_hash']!=digest:raise Conflict()
            return dict(id=again['run_id'],state='running',duplicate=True)
        if db.execute("SELECT id FROM research WHERE state='running'").fetchone():return {'state':'busy'}
        uid=uuid.uuid4().hex
        stamp=now()
        db.execute('''INSERT INTO research(id,q,created,state,stage,trace) VALUES (?,?,?,?,?,?)''',
                   (uid,question,stamp,'running','准备研究',json.dumps([dict(at=stamp,text='准备研究')],ensure_ascii=False)))
        db.execute('INSERT INTO dispatch(id,kind,payload) VALUES (?,?,?)',(uid,'from_snapshot','{}'))
        return dict(id=uid,state='running',duplicate=False,stamp=stamp)
    result=transaction(tx)
    if result.get('state')!='running' or result.get('duplicate'):return result
    library.save_input(result['id'],snapshot_id,dict(chosen,material=material,allow_supplement=allow),body,limit,key,digest)
    return dict(id=result['id'],state='running',duplicate=False,gaps=chosen['gaps'])

def execute_from_snapshot(uid):
    import factlens.library.library as library
    row=library.input_for_run(uid)
    if not row:return 'unavailable'
    selection=json.loads(row['selection'])
    material=selection['material']
    existing=query('SELECT snapshot FROM research WHERE id=?',(uid,))
    saved=None
    if existing and existing[0].get('snapshot'):
        try:saved=json.loads(existing[0]['snapshot'])
        except Exception:saved=None
    def notify(stage):mark(uid,stage)
    def blocked(*_args,**_kwargs):
        raise RuntimeError('关闭补检时不应访问外部检索')
    token=_charge(uid,'research')
    try:
        if isinstance(saved,dict) and saved.get('gatherDone') and report.resume_offer(saved):
            x=report.continue_research(saved,blocked,notify,lambda item:remember(uid,item))
        else:
            x=report.run(material.get('q') or '',blocked,notify,lambda item:remember(uid,item),materials=material,allow_supplement=selection.get('allow_supplement'))
        x['time']=now()
        x['inputId']=row['input_id']
        save(uid,x)
    except Cancelled:return 'cancelled'
    except Exception:
        query("UPDATE research SET state='error',stage='研究中断，未自动重试' WHERE id=? AND state='running'",(uid,))
        return 'error'
    finally:_uncharge(token)
    return 'ok'
