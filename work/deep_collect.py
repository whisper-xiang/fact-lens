import app,research,json
x=research.gather('工农剪刀差',app.search)
json.dump(x,open('work/deep_sources.json','w'),ensure_ascii=False)
print(len(x['docs']),x['notes'],x['questions'],x['rounds'][0].get('gaps'))
