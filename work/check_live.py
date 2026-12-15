import json,pathlib
f=pathlib.Path('FactLens/.trial.json')
old=json.loads(f.read_text());x=json.load(open('work/live.json'))
ds=x['docs'];prev={d['url'] for d in old['docs']}
used={i for r in x['rows'] for i,t in r['e']}
new=[d for d in ds if d['source']=='豆包联网' and d['url'] not in prev]
print(len(new),'new',len(used),'used',sum(ds[i]['source']=='豆包联网' for i in used),'plugin',sum(len(p) for t,ps in x['chapters'] for p,_ in ps),'chars')
print([(ds[i]['title'][:25],ds[i]['source'],ds[i]['kind']) for i in sorted(used)])
assert x['edition']=='豆包 · 深度研究' and new and any(ds[i]['source']=='豆包联网' for i in used)
assert all(t in ds[i]['text'] for row in x['rows'] for i,t in row['e'])
x['edition']='豆包联网深度研究 · 实测存档'
f.with_suffix('.tmp').write_text(json.dumps(x,ensure_ascii=False))
f.with_suffix('.tmp').replace(f)
