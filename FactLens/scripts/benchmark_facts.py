"""Read-only evaluation of frozen output, using separately reviewed semantic labels."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
from itertools import combinations
import json
from pathlib import Path
import sqlite3

from factlens.config import ROOT
from factlens.search import origincoverage, provenance

DEFAULT = ROOT / 'benchmarks/facts'
NEW = {'补检新增', '全文新增候选'}


def fingerprint(f):
    spans = [[s['claim'].get(k) for k in ('version_id','start','end','quote','statement')]
             for s in f['supports']]
    raw = json.dumps([f['kind'], f['proposition'], spans], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def located(c, docs):
    d = docs.get(c['version_id'])
    return bool(d and d.get('body_state') == '正文' and c['quote'] and
                0 <= c['start'] < c['end'] <= len(d['text']) and
                d['text'][c['start']:c['end']] == c['quote'])


def clustering(groups):
    """Each tuple is (reviewed input meaning, predicted output cluster)."""
    counts = Counter()
    for (a, x), (b, y) in combinations(groups, 2):
        if a == b:
            counts['duplicates'] += 1
            counts['merged'] += int(x == y)
        if x == y:
            counts['predicted_pairs'] += 1
            counts['false_merges'] += int(a != b)
    return counts


def provenance_pairs(b, pairs):
    edges = {frozenset((e['from_version'], e['to_version'])) for e in b.get('source_edges', [])
             if not e.get('revoked') and e['kind'] in
             ('标注转载','正文相同','疑似同稿','相邻引语重合','共同署源')}
    positive = {frozenset(p['versions']) for p in origincoverage.measure(b)['pairs']}
    predicted = []
    for p in pairs:
        key = frozenset((p['left'], p['right']))
        if len(key) != 2 or p['label'] not in ('same','unknown','independent'):
            raise ValueError('无效来源对照')
        result = 'independent' if key in positive else 'same' if key in edges else 'unknown'
        predicted.append(dict(p, result=result))
    return predicted


def run_control(case):
    """Fabricated evidence exercises the production trace and coverage algorithms."""
    b = dict(versions=[],supports=[],stats={},origins=dict(matches=[]))
    for side in ('left','right'):
        text = case[side]
        url = f'https://{side}.example/report'
        b['versions'].append(dict(version_id=side,body_state='正文',url=url,text=text,publisher=side))
        claim = dict(version_id=side,claim_type='事实',start=0,end=len(text),quote=text)
        b['supports'].append(dict(fact_id='f',support_id=side,claim=claim))
        b['origins']['matches'].append(dict(fact='f',version=side,issuer=side,quote=text,start=0))
    b['facts'] = [dict(fact_id='f',kind='事实',supports=b['supports'])]
    provenance.trace(b)
    pair = dict(left='left',right='right',label=case['label'])
    return dict(case,result=provenance_pairs(b,[pair])[0]['result'])


def evaluate(e, b, reviews, stage=None):
    docs = {d['version_id']:d for d in b['versions']}
    core = {a['id']:a for a in e['core']}
    if not core or len(core) != len(e['core']):
        raise ValueError('核心事实为空或 ID 重复')
    for a in core.values():
        if not a['anchor'].strip() or not any(a['url'] in (d.get('read_url'),d.get('url')) and
                d.get('body_state')=='正文' and a['anchor'] in d['text'] for d in docs.values()):
            raise ValueError('评测依据不可定位 '+a['id'])
    labels = {r['key']:r for r in reviews}
    if len(labels) != len(reviews):
        raise ValueError('重复评审')
    fields = ('outputs correct opinions citations located whole_doc incomplete unsupported prediction '
              'overstated incorrect duplicates merged predicted_pairs false_merges candidates novel '
              'ever_pred ever_tp final_pred final_tp delta_distinct delta_found pairs pairs_correct '
              'same same_found independent independent_found unknown unknown_found false_independent')
    m = Counter(dict.fromkeys(fields.split(),0))
    m['core'] = len(core)
    rows, groups, mentions = [], [], Counter()
    seen = set()
    for f in b['facts']:
        key = fingerprint(f)
        r = labels.get(key)
        if not r or r['text'] != f['proposition'] or key in seen:
            raise ValueError('输出或引文有变动，请先重新标注 '+key)
        seen.add(key)
        if r['grade'] not in ('supported','opinion','overstated','prediction','incomplete','incorrect','unsupported'):
            raise ValueError('未知评审等级')
        if (f['kind']=='观点') != (r['grade']=='opinion'):
            raise ValueError('输出类型与评审范围不一致')
        spans = [located(s['claim'],docs) for s in f['supports']]
        m['citations'] += len(spans)
        m['located'] += sum(spans)
        m['whole_doc'] += sum(ok and s['claim']['quote']==docs[s['claim']['version_id']]['text']
                              for ok,s in zip(spans,f['supports']))
        if r['grade']=='opinion':
            m['opinions'] += 1
            continue
        m['outputs'] += 1
        good = r['grade']=='supported' and any(spans)
        tags = set(r['atoms']) if good else set()
        if good:
            if not tags or len(r['groups'])!=len(spans) or not all(r['groups']):
                raise ValueError('缺少原子含义或归并标注')
            m['correct'] += 1
            groups.extend((g,key) for g in r['groups'])
            mentions.update(tags)
        else:
            m['unsupported' if r['grade']=='supported' else r['grade']] += 1
        rows.append(dict(text=r['text'],grade=r['grade'],note=r['note'],atoms=sorted(tags),
                         change=f.get('change',''),located=sum(spans),links=len(spans),
                         evidence=[dict(url=docs.get(s['claim']['version_id'],{}).get('url',''),
                                        start=s['claim']['start'],end=s['claim']['end'],
                                        statement=s['claim'].get('statement','')[:250],
                                        group=r['groups'][i] if good else None)
                                   for i,s in enumerate(f['supports'])]))
    if seen != set(labels):
        raise ValueError('评审包含本次未输出的记录')
    m.update(clustering(groups))
    m['mentions'] = sum(mentions.values())
    m['repeated'] = m['mentions']-len(mentions)
    m['hits'] = len(core.keys() & mentions.keys())
    # Baseline is the knowledge actually displayed before retrieval. Opinion cards
    # and unverified outputs cannot supply a confirmed fact.
    if e.get('baseline'):
        before = set(e['baseline']['propositions'])
        if not before <= {r['text'] for r in reviews}:
            raise ValueError('旧版主张缺少语义映射')
        known = {t for r in rows if r['text'] in before for t in r['atoms']}
        detected=set()
        for r in rows:
            if r['text'] in before:
                continue
            delta = set(r['atoms'])-known
            r['delta'] = sorted(delta)
            m['candidates'] += 1
            m['novel'] += int(bool(delta))
            flags = {'final':r['change'] in NEW}
            if stage is not None:
                flags['ever'] = flags['final'] or stage['labels'].get(r['text']) in NEW
            if flags['final']:
                detected.update(delta)
            for view,flag in flags.items():
                r[view] = flag
                m[view+'_pred'] += int(flag)
                m[view+'_tp'] += int(flag and bool(delta))
        m['delta_distinct'] += len(set(mentions)-known)
        m['delta_found'] += len(detected)
    pairkeys=set()
    for p in e['pairs']:
        pair=frozenset((p['left'],p['right']))
        if not pair <= docs.keys() or pair in pairkeys or not p['basis'] or any(
                p.get(side+'_url',docs[p[side]].get('url')) != docs[p[side]].get('url')
                for side in ('left','right')):
            raise ValueError('来源缺失或重复')
        pairkeys.add(pair)
    pairs = provenance_pairs(b,e['pairs'])
    for p in pairs:
        m['pairs'] += 1
        m['pairs_correct'] += int(p['label']==p['result'])
        m[p['label']] += 1
        m[p['label']+'_found'] += int(p['label']==p['result'])
        m['false_independent'] += int(p['result']=='independent' and p['label']!='independent')
    return dict(id=e['id'],topic=e['topic'],counts=dict(m),rows=rows,pairs=pairs,
                core=[dict(a,hits=mentions[a['id']]) for a in core.values()])


def ratio(a,b):
    return f'{a}/{b}（{a/b:.1%}）' if b else '—'


def render(report):
    lines=['# FactLens 事实质量验收','',
           '以冻结资料为依据。准确率指完整且有证据支持的事实或数据占比。空白分母显示为 —。','',
           '| 事件 | 核心召回 | 严格准确率 | 重复对合并 | 误合并 | 最终新增精确率 | 同源线索召回 |',
           '|---|---|---|---|---|---|---|']
    for e in report['events']+[dict(topic='合计',counts=report['total'])]:
        m=Counter(e['counts'])
        cells=[ratio(m[a],m[b]) for a,b in [('hits','core'),('correct','outputs'),('merged','duplicates'),
              ('false_merges','predicted_pairs'),('final_tp','final_pred'),('same_found','same')]]
        lines.append('| '+' | '.join([e['topic'],*cells])+' |')
    m=Counter(report['total'])
    lines += ['',f"引文定位 {ratio(m['located'],m['citations'])}，不完整输出 {m['incomplete']} 条，观点排除 {m['opinions']} 条。",
              f"合格主张中重复的原子含义占 {ratio(m['repeated'],m['mentions'])}。",
              f"来源对照三分类一致 {ratio(m['pairs_correct'],m['pairs'])}，错误独立提示 {m['false_independent']} 对，独立正例召回 {ratio(m['independent_found'],m['independent'])}。",
              '', '## 新增信息','',
              '| 观察位置 | 精确率 | 召回率 |','|---|---|---|']
    for name,v in [('各轮曾标出','ever'),('最终快照','final')]:
        lines.append(f"| {name} | {ratio(m[v+'_tp'],m[v+'_pred'])} | {ratio(m[v+'_tp'],m['novel'])} |")
    lines += ['',f"最终新增标签覆盖的不同原子含义 {ratio(m['delta_found'],m['delta_distinct'])}。全文作为引文 {m['whole_doc']} 条。",'',
              '### 独立性对照实验','',
              '以下合成样本不计入六事件分数，验证给定采集记录时的线索判断。','']
    for c in report['controls']:
        lines.append(f"- {c['basis']}。预期 {c['label']}，实际 {c['result']}。")
    for e in report['events']:
        lines += ['', '## '+e['topic'],'',f"快照 `{e['snapshot']}`",'']
        for a in e['core']:
            lines.append(f"- {'命中' if a['hits'] else '遗漏'} · [{a['claim']}]({a['url']})")
        lines += ['','### 需要复核的输出','']
        for r in e['rows']:
            if r['grade']!='supported' or (r.get('ever') and not r.get('delta')):
                lines.append('- '+r['text']+'　'+(r['note'] or '相对基线未增加已核实含义'))
        if lines[-1]=='':lines.append('没有可列条目。')
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',type=Path,default=ROOT.parent/'work/p066/replay.db')
    parser.add_argument('--dataset',type=Path,default=DEFAULT)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--prepare',type=Path,help='生成待复核的新输出清单')
    args=parser.parse_args()
    data={}
    hashes={}
    for name in ('v1','mapping','reviews','stages','controls'):
        raw=(args.dataset/(name+'.json')).read_bytes()
        data[name]=json.loads(raw)
        hashes[name]=hashlib.sha256(raw).hexdigest()
    events=data['v1']['events']
    if len(set(e['id'] for e in events))!=len(events) or not events:
        raise ValueError('事件为空或重复')
    totals=Counter()
    report=dict(inputs=hashes,events=[],controls=[run_control(c) for c in data['controls']])
    pending={}
    with closing(sqlite3.connect(args.db.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        for e in events:
            k=e['id']
            sid=data['mapping'][k]
            row=db.execute('SELECT s.members,j.q,j.checkpoint FROM search_snapshots s JOIN searches j ON s.search_id=j.search_id WHERE s.snapshot_id=?',(sid,)).fetchone()
            if not row or row[1]!=e['topic'] or json.loads(row[2])['plan']['window']!=e['window']:
                raise ValueError('快照主题或窗口不一致 '+k)
            b=json.loads(row[0])
            if b.get('partial'):raise ValueError('快照未完成')
            if args.prepare:
                pending[k]=[dict(key=fingerprint(f),text=f['proposition'],grade='',atoms=[],groups=[],note='',
                                 inputs=[s['claim'].get('statement','') for s in f['supports']]) for f in b['facts']]
                continue
            result=evaluate(e,b,data['reviews'][k],data['stages'].get(k))
            totals.update(result['counts'])
            report['events'].append(dict(result,snapshot=sid))
    if args.prepare:
        with args.prepare.open('x',encoding='utf8') as stream:
            json.dump(pending,stream,ensure_ascii=False,indent=2)
        return
    report['total']=dict(totals)
    if args.output:
        args.output.mkdir(parents=True,exist_ok=True)
        (args.output/'results.md').write_text(render(report),encoding='utf8')
        (args.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    else:print(render(report),end='')


if __name__=='__main__':
    main()
