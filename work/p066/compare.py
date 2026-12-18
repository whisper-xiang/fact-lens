from run import *
import oldhunt,oldtext,participants,ssl,urllib.error
from look import live,prior
from pathlib import Path
dest=Path(__file__).parent
oldhunt.fulltext=oldtext
class Reader:
 def __init__(self,mode):
  self.mode=mode
  self.called=set()
 def __call__(self,u):
  v=prior(u) if self.mode=='fixed' else live(u)
  if self.mode=='fixed' and not v:raise ValueError()
  if self.mode=='new' and (u in self.called or not v):
   path=dest/('extra'+hashlib.sha256(u.encode()).hexdigest())
   if not path.exists():
    assert not os.getenv("REPLAY"),u
    try:v=sourcehunt.get(u)
    except Exception as e:v=(type(e).__name__,getattr(e,'code',None),str(e)[:90])
    path.write_bytes(pickle.dumps(v))
   v=pickle.loads(path.read_bytes())
  self.called.add(u)
  if not v:raise ValueError()
  raw,url,kind=v
  if not isinstance(raw,bytes):
   if url:raise urllib.error.HTTPError(u,url,'HTTP',None,None)
   if 'CERTIFICATE' in kind:raise ssl.SSLCertVerificationError()
   raise {'PermissionError':PermissionError,'TimeoutError':TimeoutError}.get(raw,ValueError)()
  return public_news.unpack(raw,12000000),url,kind
def go(t):
 k,b,p=t
 orig=json.loads((root/f'old{k}.json').read_text()) if len(k)==1 else b
 a,r=json.loads((dest.parent/'p065'/('final'+k+'.json')).read_text())
 for mode in ('fixed','old','new'):
  h=oldhunt if mode=='old' else sourcehunt
  docs,log=h.actor_pages(b,p,r,Reader(mode))
  priorlog=json.loads((dest.parent/'p065'/('final'+k+'.out')).read_text())[0]['origins']['acquisition']['actor_attempts']
  assert [x['url'] for x in log[:10]]==[x['url'] for x in priorlog]
  extra=[]
  audit=dict(pages=0,channels=[],rooms=[],attempts=[],retrieved=[])
  h.merge_actor_pages(extra,audit,docs,a,log)
  out=h.reviewed(orig,h.archive(orig,orig,extra,audit),p)
  (dest/(mode+k+'.out')).write_text(json.dumps([out,p],ensure_ascii=False))
  print(mode,k,len(log),len(docs),[d['issuer'] for d in audit['retrieved']],[(x['kind'],x['status']) for x in log[10:]],flush=True)
with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(go,inputs()))
