from eval import *
dest=bm.ROOT/'benchmarks/participants'
events=json.loads(bm.DEFAULT.read_bytes())['events']+json.loads((dest/'new.json').read_bytes())['events']
db=sqlite3.connect(root/'replay.db')
db.executescript('create table if not exists searches(search_id text primary key,q text,checkpoint text);create table if not exists search_snapshots(snapshot_id text primary key,search_id text,members text);')
mapping={}
for k,b,p in inputs():
 e=next(x for x in events if x['topic']==p['topic'])
 orig=json.loads((root/f'old{k}.json').read_text()) if len(k)==1 else b
 local=sourcehunt.reviewed(orig,orig,p)
 def save(group,out):
  raw=json.dumps(out,ensure_ascii=False)
  sid=hashlib.sha256(raw.encode()).hexdigest()[:32]
  mapping.setdefault(group,{})[e['id']]=sid
  db.execute("insert or replace into searches values(?,?,?)",(sid,p['topic'],json.dumps(dict(plan=p))))
  db.execute("insert or replace into search_snapshots values(?,?,?)",(sid,sid,raw))
  rows=bm.evaluate(e,out)
  print(group,[d['id'] for d in rows if d['acquired']],sum(d['recognized'] for d in rows))
 print(e['id'])
 save('P0-6.2',orig)
 save('P0-6.3',local)
 for name,(a,r) in [('默认补搜',json.loads((root/('live'+k+'.json')).read_text())),('公开搜索回放',participants.leads(b,p,None,7,allhits.get))]:
  docs,log=sourcehunt.actor_pages(b,p,r,reader)
  extra=[]
  audit=dict(pages=0,channels=[],rooms=[],attempts=[],retrieved=[])
  sourcehunt.merge_actor_pages(extra,audit,docs,a,log)
  out=sourcehunt.archive(orig,orig,extra,audit)
  out=sourcehunt.reviewed(orig,out,p)
  save(name,out)
db.commit()
bm.score(db,dict(events=events),mapping)
(dest/'mapping.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2)+'\n')
