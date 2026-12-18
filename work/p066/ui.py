import sqlite3,json,library
from unittest.mock import patch
from pathlib import Path
root=Path(__file__).parent
db=sqlite3.connect(root/'replay.db')
items=[]
for key,sid in json.load(open('benchmarks/retrieval/mapping.json'))['P0-6.6 联网'].items():
 b=json.loads(db.execute('select members from search_snapshots where snapshot_id=?',(sid,)).fetchone()[0])
 with patch.object(library,'load_snapshot',return_value=b):
  items.append(library.snapshot_facts(sid))
(root/'ui.json').write_text(json.dumps(items))
