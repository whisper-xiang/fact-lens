import app,jobs,library,factsearch,steps,news,relate,provenance,fulltext,public_news,sourcehunt,before
from feeds import root,topics
import json,hashlib,pickle,concurrent.futures,sqlite3,uuid,sys,os
from unittest.mock import patch
cache=root/'cache'
cache.mkdir(exist_ok=True)
net=sourcehunt.get
fetch=fulltext.download
read=public_news.read
def get(u):
 p=cache/hashlib.sha256(u.encode()).hexdigest()
 if p.exists():
  x=pickle.loads(p.read_bytes())
  if x is None:raise PermissionError()
  return x
 if os.getenv('REPLAY'):raise PermissionError()
 try:
  public_news.target(u)
  x=(fetch if fulltext.permitted(u) else read)(u)
 except Exception:
  p.write_bytes(pickle.dumps(None));raise
 p.write_bytes(pickle.dumps(x))
 return x
def inputs():
 for row in jobs.query("select * from searches where stage='多跳信源追踪'"):
  sid=json.loads(row['result'])['snapshot_id']
  b=library.load_snapshot(sid)
  yield sid,b,factsearch.source_plan(b)
 for i,q in enumerate(topics):
  p=root/f'seed{i}.json'
  if not p.exists():continue
  b,plan=json.loads(p.read_text())
  yield str(i),b,plan
def seeds():
 data=json.loads((root/'initial.json').read_text())
 for i,q in enumerate(topics):
  scope=dict(q=q,window=dict(start='2026-12-03T00:00:00+00:00',end='2026-12-17T23:59:59+00:00'),languages=['en'])
  plan=steps.plan(scope);plan.update(variants=dict(en=q),terms=[])
  with patch.object(fulltext,'download',get),patch.object(public_news,'read',get):
   docs,_=news.acquire([steps.adapt(d,'公共检索') for d in data[q]],plan)
  b=relate.analyze(docs,scope);b['queries']=[q];provenance.trace(b)
  (root/f'seed{i}.json').write_text(json.dumps([b,plan],ensure_ascii=False))
  print(q,[(d['host'],d['body_state']) for d in docs],flush=True)
def baseline(t):
 k,b,p=t
 if len(k)>1:return
 fresh,a=before.hunt(b,p,([],[]),lambda s:None,reader=get)
 out=before.archive(b,dict(b,origins=dict(state='模型不可用')),fresh,a)
 (root/f'old{k}.json').write_text(json.dumps(out,ensure_ascii=False))
 print(k,len(a['attempts']),len(a['retrieved']),flush=True)
if __name__=='__main__':
 seeds()
 with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(baseline,inputs()))
