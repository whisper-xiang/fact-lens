from run import *
import participants
qs={}
for k,b,p in inputs():
 qs[k]=participants.discover(b,p)
 print(k,[a['query'] for a in qs[k]])
(root/'queries.json').write_text(json.dumps(qs,ensure_ascii=False))
