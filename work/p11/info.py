import sqlite3,json
db=sqlite3.connect('file:../work/p066/replay.db?mode=ro',uri=True)
ids=list(json.load(open('benchmarks/retrieval/mapping.json')).values())[-1]
events={k:json.loads(db.execute('select members from search_snapshots where snapshot_id=?',(v,)).fetchone()[0]) for k,v in ids.items()}
if __name__=='__main__':
 for k,b in events.items():
  print(k)
  for i,f in enumerate(b['facts']):print(i,f['kind'],len(f['supports']),f.get('change',''),f['proposition'][:105])
