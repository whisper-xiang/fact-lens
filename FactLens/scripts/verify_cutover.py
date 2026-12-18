"""Read-only audit of migrated research and one new eight-chapter acceptance run."""
from contextlib import closing
from pathlib import Path
import hashlib,json,sqlite3,sys
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.research.report as report

def audit(backup,uid):
    backup=backup.resolve()
    if hashlib.sha256(backup.read_bytes()).hexdigest()!=(backup.parent/'sha256.txt').read_text().split()[0]:
        raise ValueError('备份摘要不符')
    with closing(sqlite3.connect(jobs.DB.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('ATTACH ? AS bak',(backup.as_uri()+'?mode=ro',))
        for name in ('main','bak'):
            if db.execute(f'PRAGMA {name}.integrity_check').fetchone()[0]!='ok':raise ValueError(name+' 数据库未通过检查')
        cols=','.join('"'+r[1].replace('"','""')+'"' for r in db.execute('PRAGMA bak.table_info(research)'))
        if db.execute(f'SELECT {cols} FROM bak.research EXCEPT SELECT {cols} FROM main.research LIMIT 1').fetchone():
            raise ValueError('原有任务发生变化')
        def verify(run_id,x):
            located=library.locations(run_id)
            quotes=[(i,q) for r in x.get('rows',[]) for i,q in r.get('e',[])]
            for key in quotes:
                ref=located.get(key)
                if not ref:raise ValueError('缺失引文 '+run_id)
                i,quote=key
                if x['docs'][i]['text'][ref['start']:ref['end']]!=quote:raise ValueError('原文不符 '+run_id)
            return len(quotes)
        old=db.execute('SELECT id,result FROM bak.research').fetchall()
        print('历史记录',len(old),'历史引文',sum(verify(k,json.loads(v)) for k,v in old if v))
        if uid in {k for k,v in old}:raise ValueError('验收任务必须在切换后创建')
        state,stage,result=db.execute('SELECT state,stage,result FROM main.research WHERE id=?',(uid,)).fetchone()
        if state!='done':print(state,stage);return False
        x=json.loads(result)
        print('新报告引文',verify(uid,x),'原子事实',len(x.get('facts',[])))
        print('收录',len(x['docs']),'正文或节选',sum(d['kind'] in library.READ_KINDS for d in x['docs']))
        print('资料库',x.get('libraryStats'),'正文',x.get('stats'))
        print('附录',{k:len(v) for k,v in x['appendices'].items()})
        results=report.evaluate(x)
        results.append(dict(name='章节与八章样稿一致',passed=[t for t,_ in x['chapters']]==report.HISTORY))
        results.append(dict(name='大纲任务均做了检索',passed=all(q.get('searched') for q in x['questions'])))
        results.append(dict(name='已提取候选原子事实',passed=bool(x.get('facts'))))
        for row in results:print('通过' if row['passed'] else '未通过',row['name'])
        return all(row['passed'] for row in results)

if __name__=='__main__':
    sys.exit(0 if audit(Path(sys.argv[1]),sys.argv[2]) else 1)
