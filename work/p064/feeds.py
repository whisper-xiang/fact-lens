import json,urllib.parse as u,urllib.request as req,channels,concurrent.futures,hashlib
from pathlib import Path
root=Path(__file__).parent
def get(q,mode='news'):
 p=root/(mode+hashlib.sha256(q.encode()).hexdigest()[:14]+'.json')
 if p.exists():return json.loads(p.read_text())
 url='https://www.bing.com/'+('news/' if mode=='news' else '')+'search?'+u.urlencode(dict(q=q,format='rss',setlang='en-US'))
 try:
  with req.urlopen(url,timeout=14) as r: rows=channels.parse_feed(r.read(1000000),'Bing')
  for d in rows:
   if u.urlsplit(d['url']).hostname=='www.bing.com':d['url']=u.parse_qs(u.urlsplit(d['url']).query).get('url',[d['url']])[0]
  p.write_text(json.dumps(rows,ensure_ascii=False))
  return rows
 except Exception as e:print(type(e).__name__,q,flush=True);return []
topics=['November 2026 global temperature record','Foundayo FDA approval type 2 diabetes December 2026','Gemini Live Duplex 1 launch December 2026']
def run(q):
 for mode in ['news','web']:
  r=get(q,mode);print(q,mode,len(r),[(d['url'][:39],d['title'][:30]) for d in r[:5]],flush=True)
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(run,topics))
