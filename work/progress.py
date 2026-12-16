import sqlite3,json,collections
db=sqlite3.connect('file:FactLens/research.sqlite3?mode=ro',uri=True)
s=db.execute('select state,stage,coalesce(result,snapshot) from research where id=?',('4037255965394f198c992fccff2a6617',)).fetchone()
print(s[:2])
if s[2]:
 x=json.loads(s[2])
 print(x['notes'],[q['question'] for q in x['questions']])
 print('docs',len(x['docs']),collections.Counter(d.get('access') for d in x['docs']))
 print([(i,d['title'][:35],len(d['text'])) for i,d in enumerate(x['docs']) if 'readUrl' in d])
 print(x.get('stats'))
 print([len(d['paragraphs']) for d in x.get('drafts',[])])
