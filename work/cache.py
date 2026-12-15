import json
d,n,w,c,r=json.load(open('work/trial.json'))
assert all(t in d[i]['text'] for row in r for i,t in row['e'])
assert sum(len(ps) for title,ps in c)==len(r)
used={i for row in r for i,t in row['e']}
print(len(used),len(r),sum(len(t) for title,ps in c for t,ids in ps))
for j,doc in enumerate(d):
 if j in used:print(j,doc['title'][:32])
doc=dict(q='工农剪刀差',docs=d,notes=n,queries=w,chapters=c,rows=r,mode='豆包 Seed 2.1',edition='豆包深度研究 · 实测存档')
json.dump(doc,open('FactLens/.trial.json','w'),ensure_ascii=False)
