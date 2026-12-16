"""Local online research tasks. Pasted documents never enter this queue."""
from pathlib import Path
from contextlib import closing
import json,sqlite3,threading,uuid
from datetime import datetime
import research

DB=Path(__file__).with_name('research.sqlite3')
class Cancelled(Exception):pass

def query(sql,args=()):
    with closing(sqlite3.connect(DB,timeout=10)) as db,db:
        db.row_factory=sqlite3.Row
        return [dict(row) for row in db.execute(sql,args).fetchall()]

def init():
    query('''CREATE TABLE IF NOT EXISTS research(
        id TEXT PRIMARY KEY,q TEXT NOT NULL,created TEXT,state TEXT,
        stage TEXT,snapshot TEXT,result TEXT)''')
    query("UPDATE research SET state='interrupted',stage='服务已重启，未自动重发请求' WHERE state='running'")

def listing():
    return query("SELECT id,q,created,state,stage FROM research ORDER BY created DESC LIMIT 100")

def get(uid):
    matches=query('SELECT id,q,created,state,stage,result FROM research WHERE id=?',(uid,))
    if not matches:return {'state':'missing'}
    row=matches[0]
    row['result']=json.loads(row['result']) if row['result'] else None
    return row

def save(uid,x):
    query("UPDATE research SET state='done',stage='研究完成',snapshot=NULL,result=? WHERE id=? AND state='running'",
          (json.dumps(x,ensure_ascii=False),uid))

def execute(uid,q,search):
    def notify(stage):
        if not query("UPDATE research SET stage=? WHERE id=? AND state='running' RETURNING id",(stage,uid)):
            raise Cancelled()
    def checkpoint(x):
        query("UPDATE research SET snapshot=? WHERE id=? AND state='running'",(json.dumps(x,ensure_ascii=False),uid))
    try:
        x=research.gather(q,search,notify)
        checkpoint(x)
        notify('根据各问题分别研读材料、撰写正文')
        research.compose(x,notify)
        checkpoint(x)
        notify('检查引文与数据')
        research.review(x,notify)
        x['time']=datetime.now().astimezone().isoformat()
        save(uid,x)
    except Cancelled:pass
    except Exception:
        query("UPDATE research SET state='error',stage='研究中断，未自动重试' WHERE id=? AND state='running'",(uid,))

def submit(q,search):
    uid=uuid.uuid4().hex
    rows=query("""INSERT INTO research(id,q,created,state,stage)
        SELECT ?,?,?,'running','准备研究' WHERE NOT EXISTS(SELECT 1 FROM research WHERE state='running') RETURNING id""",
        (uid,q,datetime.now().astimezone().isoformat()))
    if not rows:return {'state':'busy'}
    threading.Thread(target=execute,args=(uid,q,search),daemon=True).start()
    return dict(id=uid,state='running')

def remove(uid):
    query("DELETE FROM research WHERE id=?",(uid,))
    return {'ok':True}
