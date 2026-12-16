import app,research,json
x=json.load(open('work/deep_sources.json'))
research.compose(x)
json.dump(x,open('work/deep_draft.json','w'),ensure_ascii=False)
print([len(s['paragraphs']) for s in x['drafts']])
research.review(x)
json.dump(x,open('work/deep_report.json','w'),ensure_ascii=False)
print(x['stats'],x['notes'])
