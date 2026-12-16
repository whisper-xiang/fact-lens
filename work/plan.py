import app,research,ark,json
p=ark.model(research.PLAN,dict(topic='工农剪刀差'),3000)
print(str(p)[:850])
json.dump(p,open('work/plan.json','w'))
