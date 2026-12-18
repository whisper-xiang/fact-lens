from run import *
import previous,participants
from pathlib import Path
dest=Path(__file__).parent
def go(t):
 k,b,p=t
 name=sys.argv[1]
 path=dest/(name+k+'.json')
 if path.exists():return
 a,r=(previous if name=='before' else participants).leads(b,p,None,7)
 path.write_text(json.dumps([a,r],ensure_ascii=False))
 print(k,[(x.get('engine'),x['state'],x['hits']) for x in a],flush=True)
if __name__=="__main__":
 with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(go,inputs()))
