import app,research,ark,json,international
x=json.load(open('work/source_round2.json'))
plan=json.load(open('work/plan.json'))
x['questions']=research.parse_plan(plan)
x['notes'].append('复测复用两轮检索，补入单独生成的问题及英文材料')
print(international.terms(plan))
for term in international.terms(plan):
    for db in ('OpenAlex','Crossref'):
        try:research.merge(x['docs'],international.fetch(term,db))
        except Exception:print(db,'unavailable')
    x['queries'].append('补充英文查询 · '+term)
print('en',sum(bool(d.get('englishSearch')) for d in x['docs']))
json.dump(x,open('work/deep_sources.json','w'),ensure_ascii=False)
exec(open('work/deep_write.py').read())
