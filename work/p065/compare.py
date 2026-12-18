from live import dest
from run import *
import participants
def page(url):
 path=dest/hashlib.sha256(url.encode()).hexdigest()
 old=cache/path.name
 if old.exists():
  value=pickle.loads(old.read_bytes())
 elif path.exists():value=pickle.loads(path.read_bytes())
 else:
  try:value=net(url)
  except Exception:value=None
  path.write_bytes(pickle.dumps(value))
 if not value:raise ValueError()
 raw,url,kind=value
 return public_news.unpack(raw,12000000),url,kind
def go(t):
 k,b,p=t
 orig=json.loads((root/f'old{k}.json').read_text()) if len(k)==1 else b
 for name in ('before','final'):
  a,r=json.loads((dest/(name+k+'.json')).read_text())
  docs,log=sourcehunt.actor_pages(b,p,r,page)
  extra=[]
  audit=dict(pages=0,channels=[],rooms=[],attempts=[],retrieved=[])
  sourcehunt.merge_actor_pages(extra,audit,docs,a,log)
  out=sourcehunt.reviewed(orig,sourcehunt.archive(orig,orig,extra,audit),p)
  (dest/(name+k+'.out')).write_text(json.dumps([out,p],ensure_ascii=False))
  print(name,k,len(log),[(d['issuer'],d['url'][:50]) for d in audit['retrieved']],flush=True)
with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(go,inputs()))
