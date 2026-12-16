import sys,copy,json
from pathlib import Path
sys.path.insert(0,'FactLens')
import app,jobs,report
uid=sys.argv[1]
x=jobs.get(uid)['result']
assert not x['readerCheck']['completed']
x['thread']=''
x['drafts']=[]
for i,q in enumerate(x['questions']):
 ps=[r for r in x['rows'] if r['question']==i and not r.get('part')]
 for p in ps:
  if p['verdict']!='未复核':p['_checked']=dict(decision='保留',reason=p['reason'])
 x['drafts'].append(dict(index=i,paragraphs=ps,read=list({j for p in ps for j,t in p['e']}),issues=q['issues'],missing=q['missing']))
x['previousReview']=x.pop('review')
x['revisedFrom']=uid
x['notes']=[n for n in x['notes'] if not n.startswith(('全文读者','摘要未'))]+['复用上一版已审段落，重新审读并核对改写与附录']
x['priorStats']=x['stats']
report.read_through(x,print)
print(x['readerCheck']['completed'],len(x['readerCheck']['changes']),flush=True)
def save():
 Path('work/revised.json').write_text(json.dumps(x,ensure_ascii=False))
save()
report.verify(x,print)
x['stats']['read']=x['priorStats']['read']
x['stats']['englishRead']=x['priorStats']['englishRead']
save()
report.appendices(x,print)
save()
print(x['quality'],x['stats'])
