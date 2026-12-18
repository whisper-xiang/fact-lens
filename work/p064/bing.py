from run import *
import participants
def go(t):
 k,b,p=t
 a,r=participants.leads(b,p,None,7)
 (root/('live'+k+'.json')).write_text(json.dumps([a,r]))
 print(k,[(x['state'],x['hits']) for x in a],flush=True)
with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(go,inputs()))
