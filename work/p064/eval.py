from refine import *
import originalreview,origincoverage,benchmark_originals as bm
def reader(u):
 raw,url,k=get(u)
 return public_news.unpack(raw,12000000),url,k
def run(t):
 k,b,p=t
 orig=json.loads((root/f'old{k}.json').read_text()) if len(k)==1 else b
 before=bm.origincoverage.inventory(orig)
 a,r=participants.leads(b,p,None,7,allhits.get)
 docs,log=sourcehunt.actor_pages(b,p,r,reader)
 result,local=originalreview.review(orig,p)
 print(k,'Local:',[(m['issuer'],m['title'][:28]) for m in local])
 print('Extra:',[(d['url'][:39],d.get('retrieved',{}).get('issuer')) for d in docs])
 print('Log:',[(d['url'].split('/')[2],d['status']) for d in log])
if __name__=='__main__':
 for t in inputs():run(t)
