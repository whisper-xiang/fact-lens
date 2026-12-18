from pathlib import Path
import hashlib,pickle,json,concurrent.futures
import sourcehunt
root=Path(__file__).parent
cache=root/'live'
cache.mkdir(exist_ok=True)
def capture(u):
 path=cache/hashlib.sha256(u.encode()).hexdigest()
 if path.exists():return
 try:x=sourcehunt.get(u)
 except Exception as e:
  x=(type(e).__name__,getattr(e,'code',None),str(e)[:60])
  print(u[:58],x,flush=True)
 path.write_bytes(pickle.dumps(x))
if __name__=='__main__':
 data=json.load(open('benchmarks/engines/audit.json'))['P0-6.5']
 with concurrent.futures.ThreadPoolExecutor(5) as pool:list(pool.map(capture,dict.fromkeys(d['url'] for a in data.values() for d in a['pages'])))
