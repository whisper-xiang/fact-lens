"""Pause dispatch, back up SQLite, and check the restored copy."""
import hashlib,json,sqlite3,subprocess
from contextlib import closing
from pathlib import Path
import factlens.queue.jobs as jobs
from factlens.config import ROOT

def code_version():
    try:
        return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    except Exception:
        return 'unknown'

def counts(path):
    with closing(sqlite3.connect(path)) as db:
        integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
        tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        def count(name):
            if name not in tables:return 0
            return db.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]
        return dict(integrity=integrity,research=count('research'),citations=count('citations'))

def backup(dest):
    """Stop new dispatch, copy the live database, and compare a restored file."""
    dest=Path(dest)
    dest.mkdir(parents=True,exist_ok=True)
    jobs.init(interrupt=False)
    jobs.set_paused(True)
    try:
        target=dest/'research.sqlite3'
        with closing(sqlite3.connect(jobs.DB)) as source,closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
        digest=hashlib.sha256(target.read_bytes()).hexdigest()
        (dest/'sha256.txt').write_text(digest+'  research.sqlite3\n')
        (dest/'version.txt').write_text(code_version()+'\n')
        live=counts(jobs.DB)
        restored=counts(target)
        (dest/'counts.json').write_text(json.dumps(dict(live=live,restored=restored),ensure_ascii=False,indent=2))
        if restored['integrity']!='ok' or live['research']!=restored['research'] or live['citations']!=restored['citations']:
            raise ValueError('恢复副本与原库不一致')
        return dict(path=str(target),sha256=digest,version=code_version(),research=live['research'],citations=live['citations'])
    finally:
        jobs.set_paused(False)

if __name__=='__main__':
    import sys
    print(json.dumps(backup(sys.argv[1]),ensure_ascii=False))
