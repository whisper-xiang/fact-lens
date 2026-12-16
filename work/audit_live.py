import sqlite3,json,collections
db=sqlite3.connect('file:FactLens/research.sqlite3?mode=ro',uri=True)
record=db.execute('select result from research where id=?',('4037255965394f198c992fccff2a6617',)).fetchone()
x=json.loads(record[0])
rows=x['rows']; docs=x['docs']
seen=set();evs=0
for i,row in enumerate(rows):
 for k,(doc,t) in enumerate(row['e']):
    idx,start=map(int,row['locations'][k].split('.'))
    assert idx-1==doc and docs[doc]['text'][start:start+len(t)]==t
    evs+=1;seen.add(doc)
 print(i,row['verdict'],row['text'][:120])
paragraphs=[p for t,ps in x['chapters'] for p in ps]
assert len(paragraphs)==len(rows)
for (body,ids),row in zip(paragraphs,rows):
 assert body==row['body'] and ids==sorted(set(d for d,t in row['e']))
assert len(seen)==x['stats']['used']
print('passages',evs,'sources',len(seen),'chapters',len(x['chapters']),'chars',sum(len(p[0]) for p in paragraphs))
print('source types',collections.Counter(docs[i]['kind'] for i in seen))
print('issues',[(a['decision'], a['reason'][:70]) for a in x['review'] if a['row'] is None])
print('chapter problems', [q['issues'] for q in x['questions']])
