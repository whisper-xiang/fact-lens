from info import *
for k,b in events.items():
 print(k)
 idx={d['version_id']:i for i,d in enumerate(b['versions'])}
 for i,d in enumerate(b['versions']):
  if d.get('body_state')=='正文':print(i,d['url'].split('/')[2],d['title'][:28],len(d['text']))
 for i,f in enumerate(b['facts']):
  if k in ['regulatory','tech']:continue
  print(i,[idx[s['claim']['version_id']] for s in f['supports']],f['supports'][0]['claim']['quote'][:145])
