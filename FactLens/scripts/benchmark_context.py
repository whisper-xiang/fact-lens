"""P1-3 paired evaluation. The frozen P1-2 output must reproduce before scoring."""
import argparse
from collections import Counter
from contextlib import closing
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3

from factlens.search import context
from scripts import benchmark_atomic as atomic
from scripts import benchmark_facts as bench

DEFAULT = atomic.DEFAULT.parent / 'context'


def signature(f):
    values = [bench.fingerprint(f), f.get('context'), f.get('subject'), f.get('action'),
              f.get('scope'), f.get('value'), f.get('unit'), f.get('period')]
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def audit_rows(bundle):
    docs = {d['version_id']: d for d in bundle['versions']}
    for f in bundle['facts']:
        if not f.get('refined'):
            continue
        link = f.get('context')
        if link and (not bench.located(link, docs) or
                     not any(s['claim']['version_id']==link['version_id'] and s['claim'].get('context')==link
                             for s in f['supports'])):
            raise ValueError('补充引文与正文不一致')
        yield dict(key=bench.fingerprint(f), signature=signature(f), text=f['proposition'],
                   kind=f['kind'], grade='', issue='', atoms=[], groups=[], note='',
                   context=link, quotes=[s['claim']['quote'] for s in f['supports']])


def score(e, old, new, labels, issues, reviews):
    e = dict(e, baseline=None)  # The novelty task is not part of this comparison.
    expected = {r['key']:r for r in audit_rows(new)}
    actual = {r['key']:r for r in reviews}
    if len(actual)!=len(reviews) or set(expected)!=set(actual):
        raise ValueError('复核清单变化，请重新导出 '+e['id'])
    for k,r in actual.items():
        if r['signature']!=expected[k]['signature'] or not r['grade'] or 'issue' not in r:
            raise ValueError('上下文或主张变化，请复核 '+k)
    issues = issues | {k:r['issue'] for k,r in actual.items()}
    before = atomic.assess(e,old,labels,issues)
    after = atomic.assess(e,new,labels | actual,issues)
    return before,after


def render(report):
    lines=['# P1-3 六事件归档重读验收','',
           '同一批正文，箭头左边为复现的 P1-2，右边为 P1-3。分母不含观点。','',
           '|事件|事实准确率|语义结构完整率|核心事实召回率|','|---|---|---|---|']
    for e in report['events']+[report['total']]:
        cells=[e['topic']]
        for num,den in [('correct','outputs'),('structured','outputs'),('hits','core')]:
            cells.append(' → '.join(bench.ratio(e[v]['counts'][num],e[v]['counts'][den])
                                    for v in ('before','after')))
        lines.append('| '+' | '.join(cells)+' |')
    lines+=['','## 变更与剩余问题','']
    for e in report['events']:
        changes=e['changes']
        lines+=['### '+e['topic'],'',
                f"涉及 {len(changes)} 张原卡，拆分 {sum(len(x['children'])>1 for x in changes)} 张，转线索 {sum(not x['children'] for x in changes)} 张。",'']
        lines+=['- 未召回　'+e['core'][k] for k in e['after']['missing']]
        lines+=['- '+row['key'][:10]+'　'+'、'.join(row['issues']) for row in e['after']['rows'] if row['issues']]
        lines+=['']
    return '\n'.join(lines)


def load(path):
    return json.loads(path.read_text())


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',required=True,type=Path)
    parser.add_argument('--prepare',type=Path)
    parser.add_argument('--reviews',type=Path,default=DEFAULT/'reviews.json')
    parser.add_argument('--output',type=Path,default=DEFAULT)
    parser.add_argument('--verify-pipeline',action='store_true')
    args=parser.parse_args()
    frozen=load(atomic.DEFAULT/'results.json')['events']
    labels=load(bench.DEFAULT/'reviews.json')
    audit=load(atomic.DEFAULT/'reviews.json')
    mapping=load(bench.DEFAULT/'mapping.json')
    reviews={} if args.prepare else load(args.reviews)
    totals={v:Counter() for v in ('before','after')}
    report=dict(events=[],pipeline=args.verify_pipeline)
    pending={}
    with closing(sqlite3.connect(args.db.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        for e,saved in zip(load(bench.DEFAULT/'v1.json')['events'],frozen,strict=True):
            k=e['id']
            sid=mapping[k]
            row=db.execute('SELECT s.members,j.q,j.checkpoint FROM search_snapshots s JOIN searches j ON s.search_id=j.search_id WHERE snapshot_id=?',(sid,)).fetchone()
            if not row or sid!=saved['snapshot'] or row[1]!=e['topic'] or json.loads(row[2])['plan']['window']!=e['window']:
                raise ValueError('快照或窗口不一致 '+k)
            base=json.loads(row[0])
            if base.get('partial'):
                raise ValueError('快照未完成')
            old=atomic.replay(base,e['topic'])
            new=context.refine(deepcopy(old))
            if args.verify_pipeline:
                atomic.verify_pipeline(base,new)
            if args.prepare:
                pending[k]=list(audit_rows(new))
                continue
            original={r['key']:r for r in labels[k]+audit[k] if 'grade' in r}
            issues={r['key']:r['issue'] for r in audit[k]}
            before,after=score(e,old,new,original,issues,reviews[k])
            if before!=saved['after']:
                raise ValueError('P1-2 未复现 '+k)
            report['events'].append(dict(topic=e['topic'],snapshot=sid,core=saved['core'],
                                         before=before,after=after,changes=new.get('refinements',[])))
            totals['before'].update(before['counts'])
            totals['after'].update(after['counts'])
    if args.prepare:
        with args.prepare.open('x') as stream:
            json.dump(pending,stream,ensure_ascii=False,indent=2)
        return
    report['total']=dict(topic='合计',**{v:dict(counts=dict(c)) for v,c in totals.items()})
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (args.output/'results.md').write_text(render(report))
    print(report['total'])


if __name__=='__main__':
    main()
