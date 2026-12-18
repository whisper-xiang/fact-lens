from refine import *
def candidates(t):
 k,b,p=t
 audit,rows=participants.leads(b,p,None,7,lambda q:allhits[q])
 ds=participants.shortlist(rows,p,b['versions'])
 print(k,[(d['url'].split('/')[2],d['title'][:12]) for d in ds],flush=True)
 return ds
def fetchone(d):
 try:get(d['url'])
 except Exception:pass
if __name__=='__main__':
 ds=[d for t in inputs() for d in candidates(t)]
 with concurrent.futures.ThreadPoolExecutor(6) as pool:list(pool.map(fetchone,ds))
