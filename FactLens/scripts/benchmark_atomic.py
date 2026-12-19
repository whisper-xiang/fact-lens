"""Replay the production offline reread against immutable P1-1 archives."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import os
from unittest.mock import patch

from factlens.search import atoms, local_atoms, reading
from scripts import benchmark_facts as bench

DEFAULT = bench.DEFAULT.parent / 'atomic'


def replay(base, topic):
    docs = [dict(d) for d in base['versions'] if d['body_state']=='正文']
    plan = dict(topic=topic, queries=base['queries'], known=[f['proposition'] for f in base['facts']])
    stats = atoms.extract(docs, plan, None, lambda _: None)
    if any('未安装' in error for error in stats['errors']):
        raise RuntimeError('请先安装 requirements-local.txt')
    return reading.reconcile(base, docs, {}, None)


def verify_pipeline(base, expected):
    """Run a real reread job in an isolated DB and check the saved and displayed cards."""
    from factlens.library import library
    from factlens.queue import jobs
    from factlens.search import factsearch

    with tempfile.TemporaryDirectory() as folder, patch.object(jobs,'DB',Path(folder)/'replay.db'), patch.dict(os.environ,FACTLENS_OFFLINE='1'):
        jobs.init()
        parent=library.save_bundle('input',base,False,0,0,0,0)
        body=dict(q=base['queries'][0],reread_snapshot=parent,max_model_requests=0)
        uid=jobs.start_search(body,'verify')['id']
        if factsearch.execute(uid)!='ok':
            raise RuntimeError('归档重读任务未完成')
        row=jobs.query('SELECT result FROM searches WHERE search_id=?',(uid,))[0]
        sid=json.loads(row['result'])['snapshot_id']
        saved=library.load_snapshot(sid)
        view=library.snapshot_facts(sid)
        if ([bench.fingerprint(f) for f in saved['facts']] != [bench.fingerprint(f) for f in expected['facts']]
                or [c['text'] for c in view['facts']] != [f['proposition'] for f in expected['facts']]):
            raise ValueError('任务输出与离线评测不一致')


def assess(event, bundle, labels, issues):
    keys = [bench.fingerprint(f) for f in bundle['facts']]
    result = bench.evaluate(event, bundle, [labels[k] for k in keys])
    m = result['counts']
    counts = {k:m[k] for k in ('outputs','correct','core','hits','opinions','located','citations','whole_doc')}
    checks = {r['id']:r['issues'] for r in local_atoms.structure(bundle)}
    rows = []
    for f,key in zip(bundle['facts'],keys):
        if f['kind']=='观点':
            continue
        failures = checks[f['fact_id']]
        issues_here = failures + ([issues[key]] if issues.get(key) else [])
        c = f['supports'][0]['claim']
        rows.append(dict(key=key, subject=f['subject'], action=f['action'], period=f['period'],
                         value=f['value'], unit=f['unit'], issues=issues_here, url=c['url'],
                         start=c['start'],end=c['end'], local=c.get('extraction')=='local',
                         grade=labels[key]['grade']))
    counts.update(fields=sum(not x for x in checks.values()), structured=sum(not r['issues'] for r in rows),
                  local=sum(r['local'] for r in rows),
                  local_ok=sum(r['local'] and r['grade']=='supported' for r in rows))
    return dict(counts=counts,missing=[a['id'] for a in result['core'] if not a['hits']],rows=rows)


def render(report):
    lines = ['# P1-2 六事件增量回放','',
             '同一批归档正文，沿用 P1-1 的核心事实和准确率评审。箭头左侧为归档输出，右侧为离线重读结果。','',
             '|事件|核心事实召回|严格事实准确率|结构完整（含语义复核）|字段与短引文齐全|',
             '|---|---|---|---|---|']
    for e in report['events']+[report['total']]:
        cells = [e['topic']]
        for num,den in [('hits','core'),('correct','outputs'),('structured','outputs'),('fields','outputs')]:
            cells.append(' → '.join(bench.ratio(e[v]['counts'][num],e[v]['counts'][den]) for v in ('before','after')))
        lines.append('| '+' | '.join(cells)+' |')
    m=report['total']['after']['counts']
    lines.extend(['',f"本地新增非观点候选的准确率为 {bench.ratio(m['local_ok'],m['local'])}。"
                  f"共有 {report['retired']} 条旧孤立百分数转入线索。引文可定位 {m['located']}/{m['citations']}。",'',
                  '## 尚未召回的核心事实',''])
    for e in report['events']:
        missing = [e['core'][k] for k in e['after']['missing']]
        lines.append('- '+e['topic']+'　'+('、'.join(missing) or '无'))
    lines.extend(['','## 结构复核扣分项',''])
    for e in report['events']:
        lines.extend(['### '+e['topic'],''])
        for row in e['after']['rows']:
            if row['issues']:
                lines.append('- '+row['key'][:10]+'　'+'、'.join(row['issues']))
        lines.append('')
    return '\n'.join(lines)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',required=True,type=Path)
    parser.add_argument('--dataset',default=bench.DEFAULT,type=Path)
    parser.add_argument('--reviews',default=DEFAULT/'reviews.json',type=Path)
    parser.add_argument('--output',default=DEFAULT,type=Path)
    parser.add_argument('--prepare',type=Path)
    parser.add_argument('--verify-pipeline',action='store_true')
    args=parser.parse_args()
    data={n:json.loads((args.dataset/(n+'.json')).read_text()) for n in ('v1','mapping','reviews')}
    audit={} if args.prepare else json.loads(args.reviews.read_text())
    totals={v:Counter() for v in ('before','after')}
    report=dict(events=[],retired=0)
    pending={}
    with closing(sqlite3.connect(args.db.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        for e in data['v1']['events']:
            k=e['id']
            sid=data['mapping'][k]
            row=db.execute('SELECT s.members,j.q,j.checkpoint FROM search_snapshots s JOIN searches j ON s.search_id=j.search_id WHERE snapshot_id=?',(sid,)).fetchone()
            if not row or row[1]!=e['topic'] or json.loads(row[2])['plan']['window']!=e['window']:
                raise ValueError('快照与基准不符 '+k)
            base=json.loads(row[0])
            if base.get('partial'):raise ValueError('快照未完成')
            after=replay(base,e['topic'])
            if args.verify_pipeline:
                # The archived P1-2 scoring boundary precedes the P1-3 presentation pass.
                from copy import deepcopy
                from factlens.search import context
                verify_pipeline(base,context.refine(deepcopy(after)))
            labels={r['key']:r for r in data['reviews'][k]}
            if len(labels)!=len(data['reviews'][k]) or set(labels)!={bench.fingerprint(f) for f in base['facts']}:
                raise ValueError('基线标注不匹配 '+k)
            keys={bench.fingerprint(f) for f in after['facts']}
            if args.prepare:
                pending[k]=[dict(key=bench.fingerprint(f),text=f['proposition'],issue='',grade='',atoms=[],groups=[],note='',
                                 quotes=[s['claim']['quote'] for s in f['supports']]) for f in after['facts']
                            if bench.fingerprint(f) not in labels]
                continue
            if len({r['key'] for r in audit[k]})!=len(audit[k]):raise ValueError('重复复核')
            issues={r['key']:r['issue'] for r in audit[k]}
            extra={r['key']:r for r in audit[k] if 'grade' in r}
            if keys-set(labels)!=set(extra) or set(issues)-keys-set(labels):
                raise ValueError('输出变化，需重新评审 '+k)
            item=dict(topic=e['topic'],snapshot=sid,core={a['id']:a['claim'] for a in e['core']},
                      before=assess(e,base,labels,issues),after=assess(e,after,labels|extra,issues))
            report['events'].append(item)
            report['retired']+=after['recall']['retired']
            for v in totals:totals[v].update(item[v]['counts'])
    if args.prepare:
        with args.prepare.open('x') as stream:json.dump(pending,stream,ensure_ascii=False,indent=2)
        return
    report['total']=dict(topic='合计',**{v:dict(counts=dict(c)) for v,c in totals.items()})
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (args.output/'results.md').write_text(render(report))
    print(report['total'])


if __name__=='__main__':
    main()
