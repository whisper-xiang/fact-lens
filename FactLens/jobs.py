"""Local online research tasks. Pasted documents never enter this queue."""
from pathlib import Path
from contextlib import closing
import json,sqlite3,threading,uuid
from datetime import datetime
import report

DB=Path(__file__).with_name('research.sqlite3')
class Cancelled(Exception):pass

def query(sql,args=()):
    with closing(sqlite3.connect(DB,timeout=10)) as db,db:
        db.row_factory=sqlite3.Row
        return [dict(row) for row in db.execute(sql,args).fetchall()]

def init():
    query('''CREATE TABLE IF NOT EXISTS research(
        id TEXT PRIMARY KEY,q TEXT NOT NULL,created TEXT,state TEXT,
        stage TEXT,snapshot TEXT,result TEXT,trace TEXT)''')
    if 'trace' not in {row['name'] for row in query('PRAGMA table_info(research)')}:
        query('ALTER TABLE research ADD COLUMN trace TEXT')
    query("UPDATE research SET state='interrupted',stage='服务已重启，未自动重发请求' WHERE state='running'")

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

def get(uid):
    matches=query('SELECT id,q,created,state,stage,result,trace,snapshot FROM research WHERE id=?',(uid,))
    if not matches:return {'state':'missing'}
    row=matches[0]
    row['result']=json.loads(row['result']) if row['result'] else None
    raw_trace=row.pop('trace',None)
    raw_snap=row.pop('snapshot',None)
    if row['state'] in ('running','error','interrupted'):
        try:row['trace']=json.loads(raw_trace or '[]')
        except Exception:row['trace']=[]
        if not isinstance(row['trace'],list):row['trace']=[]
        if row['state']=='running':row['brief']=summarize(raw_snap)
    return row

def save(uid,x):
    query("UPDATE research SET state='done',stage='研究完成',snapshot=NULL,result=? WHERE id=? AND state='running'",
          (json.dumps(x,ensure_ascii=False),uid))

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
    query("UPDATE research SET snapshot=? WHERE id=? AND state='running'",(json.dumps(x,ensure_ascii=False),uid))

def execute(uid,q,search,fixed=None):
    def notify(stage):mark(uid,stage)
    try:
        x=report.run(q,search,notify,lambda item:remember(uid,item),fixed)
        x['time']=datetime.now().astimezone().isoformat()
        save(uid,x)
    except Cancelled:pass
    except Exception:
        query("UPDATE research SET state='error',stage='研究中断，未自动重试' WHERE id=? AND state='running'",(uid,))

def submit(q,search,fixed=None):
    fixed=report.validate_outline(fixed)
    uid=uuid.uuid4().hex
    now=datetime.now().astimezone().isoformat(timespec='seconds')
    rows=query("""INSERT INTO research(id,q,created,state,stage,trace)
        SELECT ?,?,?,'running','准备研究',? WHERE NOT EXISTS(SELECT 1 FROM research WHERE state='running') RETURNING id""",
        (uid,q,now,json.dumps([dict(at=now,text='准备研究')],ensure_ascii=False)))
    if not rows:return {'state':'busy'}
    threading.Thread(target=execute,args=(uid,q,search,fixed),daemon=True).start()
    return dict(id=uid,state='running')

def remove(uid):
    query("DELETE FROM research WHERE id=?",(uid,))
    return {'ok':True}
