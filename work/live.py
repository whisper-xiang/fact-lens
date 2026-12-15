import app,json
x=app.run({'q':'工农剪刀差','deep':True})
print(x['notes'],x['queries'],flush=True)
print([(i,d['title'][:40]) for i,d in enumerate(x['docs']) if d['source']=='豆包联网'][:16])
print(x['edition'],[t for t,_ in x['chapters']],len(x['rows']))
json.dump(x,open('work/live.json','w'),ensure_ascii=False)
