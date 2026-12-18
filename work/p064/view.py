from refine import *
import gzip
for k,b,p in inputs():
 actors,rows=participants.leads(b,p,None,7,allhits.get)
 for d in participants.shortlist(rows,p,b['versions']):
  u=d['url']
  if not any(z in u for z in ('nab.org','minospace','miit.','apnews','investor.','fda.gov','copernicus','deepmind.','federalreserve')):continue
  try:raw,v,kind=get(u)
  except Exception:print('fail',u[:73]);continue
  if raw.startswith(b'\x1f\x8b'):raw=gzip.decompress(raw)
  t,title,date,fmt,name=sourcehunt.parse(raw,kind,dict(label=d['title']))
  print(u[:68],date,len(t),t[:74])
