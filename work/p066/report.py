import sqlite3,json,hashlib
from pathlib import Path
import benchmark_originals as bm
root=Path(__file__).parent
dest=bm.ROOT/'benchmarks/retrieval'
events=json.loads(bm.DEFAULT.read_bytes())['events']+json.loads((dest.parent/'participants/new.json').read_bytes())['events']
db=sqlite3.connect(root/'replay.db')
db.executescript('create table if not exists searches(search_id text primary key,q text,checkpoint text);create table if not exists search_snapshots(snapshot_id text primary key,search_id text,members text);')
mapping={}
audit={}
for name,group in [('baseline','P0-6.5 存档'),('fixed','P0-6.6 存档'),('old','P0-6.5 联网'),('new','P0-6.6 联网')]:
 mapping[group]={}
 audit[group]={}
 for path in sorted((root.parent/'p065').glob('final*.out') if name=='baseline' else root.glob(name+'*.out')):
  b,p=json.loads(path.read_bytes())
  e=next(e for e in events if e['topic']==p['topic'])
  raw=json.dumps(b,ensure_ascii=False)
  sid=hashlib.sha256(raw.encode()).hexdigest()[:32]
  mapping[group][e['id']]=sid
  db.execute('insert or replace into searches values(?,?,?)',(sid,p['topic'],json.dumps(dict(plan=p))))
  db.execute('insert or replace into search_snapshots values(?,?,?)',(sid,sid,raw))
  a=b['origins']['acquisition']
  audit[group][e['id']]=dict(queries=[dict(engine=r.get('engine','Bing Web'),**{k:r[k] for k in ('query','role','state','raw','fallback','hits') if k in r}) for r in a['actors']],pages=[{k:r[k] for k in ('kind','url','status','engine','detail','reference','parent') if k in r} for r in a['actor_attempts']])
db.commit()
bm.score(db,dict(events=events),mapping)
for f,doc in [('mapping',mapping),('audit',audit)]:
 (dest/(f+'.json')).write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
