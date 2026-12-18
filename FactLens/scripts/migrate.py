"""Run with the service stopped. Refuse a stale or incomplete backup."""
import hashlib,json,sqlite3,sys
from pathlib import Path
from contextlib import closing
import factlens.queue.jobs as jobs
import factlens.library.library as library

def check(backup):
    with closing(sqlite3.connect(jobs.DB.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('ATTACH ? AS original',(backup.as_uri()+'?mode=ro',))
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('数据库检查失败')
        for a,b in [('main','original'),('original','main')]:
            cols=','.join('"'+r[1].replace('"','""')+'"' for r in db.execute('PRAGMA original.table_info(research)'))
            if db.execute(f'SELECT {cols} FROM {a}.research EXCEPT SELECT {cols} FROM {b}.research LIMIT 1').fetchone():
                raise ValueError('原始记录与备份不符')
        if db.execute("SELECT 1 FROM main.research WHERE state='running'").fetchone():raise ValueError('仍有运行中任务')

def migrate(backup):
    backup=backup.resolve()
    if backup.samefile(jobs.DB) or hashlib.sha256(backup.read_bytes()).hexdigest()!=(backup.parent/'sha256.txt').read_text().split()[0]:
        raise ValueError('请提供独立备份并核对校验和')
    check(backup)
    jobs.init(interrupt=False)
    for row in jobs.query('SELECT id,result FROM research WHERE result IS NOT NULL ORDER BY created'):
        library.ingest(row['id'],json.loads(row['result']))
    check(backup)
    for table in ('research','run_sources','documents','document_versions','passages','passage_fts','citations'):
        print(table,jobs.query('SELECT COUNT(*) AS n FROM '+table)[0]['n'])

if __name__=='__main__':migrate(Path(sys.argv[1]))
