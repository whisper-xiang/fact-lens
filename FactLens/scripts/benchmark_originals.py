"""Offline, read-only original-source benchmark. The search pipeline never imports it."""
import argparse
import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, urlencode

import factlens.search.origincoverage as origincoverage
from factlens.config import ROOT

DEFAULT = ROOT / 'benchmarks/originals/v1.json'


def canonical(url):
    u = urlsplit(url)
    if u.scheme not in ('http', 'https') or not u.hostname:
        return ''
    params = sorted((k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
                    if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid'))
    return u.netloc.lower() + u.path.rstrip('/') + '?' + urlencode(params)


def normalized(text):
    return re.sub(r'\W+', '', unicodedata.normalize('NFKC', text).casefold())


def validate(dataset):
    ids, events = set(), set()
    if not dataset['events']:
        raise ValueError('没有评测事件')
    for e in dataset['events']:
        if e['id'] in events or not e['documents']:
            raise ValueError(e['id'])
        events.add(e['id'])
        urls = set()
        start, end = map(datetime.fromisoformat, e['window'])
        for d in e['documents']:
            if d['id'] in ids or d['type'] not in ('primary','report') or not normalized(d['anchor']):
                raise ValueError(d['id'])
            ids.add(d['id'])
            if not d['publisher'] or not d['basis'] or d['upstream'] == '':
                raise ValueError(d['id'])
            stamp = datetime.fromisoformat(d['date'].replace('Z','+00:00'))
            if len(d['date']) == 10:
                # Date-only records on a boundary day require further review.
                within = start.date() < stamp.date() < end.date()
            else:
                within = stamp.tzinfo is not None and start <= stamp <= end
            if not within:
                raise ValueError('发布时间越界或无法确定 '+d['id'])
            for link in [d['url'], *d.get('aliases', [])]:
                key = canonical(link)
                if not key or key in urls:
                    raise ValueError('重复或无效的原件地址 '+link)
                urls.add(key)
        pairs = set()
        documents = {d['id'] for d in e['documents']}
        for pair in e.get('pairs', []):
            ids_pair = frozenset([pair['left'],pair['right']])
            if (len(ids_pair)!=2 or not ids_pair <= documents or ids_pair in pairs
                    or pair['label'] not in ('same','distinct','unknown','independent') or not pair['basis']):
                raise ValueError('无效对照 '+str(pair))
            pairs.add(ids_pair)
        if any(canonical(x['url']) in urls for x in e.get('excluded', [])):
            raise ValueError('正负样本重叠')


def read(db, snapshot, event):
    row = db.execute('''SELECT s.members, j.q, j.checkpoint FROM search_snapshots s
                        JOIN searches j ON s.search_id=j.search_id WHERE s.snapshot_id=?''',
                     (snapshot,)).fetchone()
    if row is None:
        raise ValueError('快照不存在 '+snapshot)
    bundle = json.loads(row[0])
    window = json.loads(row[2])['plan']['window']
    if bundle.get('partial') or row[1] != event['topic'] or [window['start'],window['end']] != event['window']:
        raise ValueError('事件、窗口或快照完整性不匹配 '+snapshot)
    return bundle


def evaluate(event, bundle):
    inventory = origincoverage.inventory(bundle)
    candidates = {}
    for d in bundle['versions']:
        url = d.get('read_url') or d.get('url','')
        candidates.setdefault(canonical(url), []).append(d)
    acquisition = (bundle.get('origins') or {}).get('acquisition', {})
    attempts = {canonical(a['url']):a['status'] for a in acquisition.get('attempts', []) + acquisition.get('actor_attempts', [])}
    results = []
    for doc in event['documents']:
        keys = [canonical(u) for u in [doc['url'], *doc.get('aliases', [])]]
        pages = [p for k in keys for p in candidates.get(k, [])]
        hits = [p for p in pages if p.get('body_state') == '正文'
                and normalized(doc['anchor']) in normalized(p.get('text',''))]
        identified = [p for p in hits if p['version_id'] in inventory]
        page = next(iter(identified or hits), None)
        attempt = next((attempts[k] for k in keys if k in attempts), '')
        if identified:
            status = '已识别'
        elif hits:
            status = '有正文，未标原件'
        elif pages:
            status = '有地址，正文或定位未通过' + (' · '+attempt if attempt else '')
        elif attempt:
            status = '尝试未命中 · '+attempt
        else:
            status = '本快照无原件记录'
        results.append(dict(id=doc['id'], type=doc['type'], upstream=doc['upstream'],
                            status=status, acquired=bool(hits), recognized=bool(identified),
                            version=page['version_id'] if page else None,
                            matched_url=(page.get('read_url') or page['url']) if page else None))
    return results


def check_pairs(event, rows, bundle):
    by_id = {r['id']: r['version'] for r in rows}
    flagged = {frozenset(p['versions']) for p in origincoverage.measure(bundle)['pairs']}
    result = []
    for pair in event.get('pairs', []):
        versions = frozenset(by_id[pair[k]] for k in ('left','right'))
        present = None not in versions
        result.append(dict(pair, present=present, flagged=present and versions in flagged))
    return result


def stats(rows):
    known = {x['upstream'] for x in rows if x['upstream']}
    result = dict(total=len(rows), known=len(known))
    for step in ('acquired','recognized'):
        found = [x for x in rows if x[step]]
        attributed = Counter(x['upstream'] for x in found if x['upstream'])
        result[step] = dict(hits=len(found), upstream=len(attributed),
                            anonymous=len(found)-sum(attributed.values()),
                            shared=sum(n-1 for n in attributed.values()))
    return result


def score(db, dataset, versions):
    validate(dataset)
    report = {}
    for label, mapping in versions.items():
        events = []
        for e in dataset['events']:
            sid = mapping[e['id']]
            bundle = read(db, sid, e)
            rows = evaluate(e, bundle)
            events.append(dict(id=e['id'], snapshot=sid, rows=rows, metrics=stats(rows),
                               pairs=check_pairs(e, rows, bundle), checks=len(origincoverage.measure(bundle)['pairs'])))
        allrows = [r for e in events for r in e['rows']]
        report[label] = dict(events=events, overall=stats(allrows),
                             primary=stats([x for x in allrows if x['type']=='primary']),
                             report=stats([x for x in allrows if x['type']=='report']))
    return report


def ratio(n,d):
    return f'{n}/{d}（{n/d:.1%}）' if d else '无样本'


def render(dataset, report, digest):
    lines = ['# 原始信源召回评测', '', f"基准版本 {dataset['version']} · SHA-256 `{digest}`", '',
             '分母只含清单内已复核的原件。正文命中要求地址或登记的等价版本与原文短语同时通过。原件识别还要求进入产品原件清单。', '',
             '| 快照组 | 样本 | 正文召回 | 原件识别召回 | 正文覆盖具名上游 | 命中匿名稿 | 同上游额外文档 |',
             '|---|---|---:|---:|---:|---:|---:|']
    for label, block in report.items():
        groups = [('全部',block['overall']),('机构原件',block['primary']),('媒体自采',block['report'])]
        groups += [(e['topic'],x['metrics']) for e,x in zip(dataset['events'],block['events'])]
        for name,m in groups:
            a=m['acquired']
            lines.append(f"| {label} | {name} | {ratio(a['hits'],m['total'])} | {ratio(m['recognized']['hits'],m['total'])} | {ratio(a['upstream'],m['known'])} | {a['anonymous']} | {a['shared']} |")
    lines += ['', '上游按清单中的消息提供方或发布链分组。具名上游覆盖衡量来源多样性，不能证明对同一主张的独立核实。匿名采访只计稿件。']
    lines += ['', '## 来源对照', '', '同源、身份未知和不同事项分别计数。每格为双方均有正文的组数 / 预先标注组数。产品没有标出独立线索不等于产品已判定同源。', '',
              '| 快照组 | 同源 | 身份未知 | 不同事项或主体 | 不应推断独立却被标为线索 | 已证实独立的召回 |',
              '|---|---:|---:|---:|---:|---:|']
    for label,block in report.items():
        pairs = [p for event in block['events'] for p in event['pairs']]
        cells = []
        for kind in ('same','unknown','distinct'):
            group = [p for p in pairs if p['label']==kind]
            cells.append(ratio(sum(p['present'] for p in group),len(group)))
        negative = [p for p in pairs if p['label']!='independent' and p['present']]
        positive = [p for p in pairs if p['label']=='independent']
        cells += [ratio(sum(p['flagged'] for p in group),len(group)) for group in (negative,positive)]
        lines.append('| '+label+' | '+' | '.join(cells)+' |')
    for i,e in enumerate(dataset['events']):
        lines += ['', '## '+e['topic'], '', e['scope'], '', '原检索窗口为 '+' 至 '.join(e['window'])+'。','']
        for label,block in report.items():
            event = block['events'][i]
            lines.append(f"- {label} 快照 `{event['snapshot']}`，产品标记的多方直接核验线索 {event['checks']} 对。")
        lines += ['', '| 原件 | 具名上游 | '+' | '.join(report)+' | 判定依据 |',
                  '|---|---|'+'---|'*len(report)+'---|']
        for j,d in enumerate(e['documents']):
            states = ' | '.join(b['events'][i]['rows'][j]['status'] for b in report.values())
            lines.append(f"| [{d['publisher']} · {d['title']}]({d['url']}) | {d['upstream'] or '未知'} | {states} | {d['basis']} |")
        if e.get('excluded'):lines += ['', '### 未计入分母的材料', '']
        for d in e.get('excluded',[]):
            lines.append(f"- [{urlsplit(d['url']).hostname}]({d['url']})　{d['reason']}")
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',type=Path,default=ROOT/'research.sqlite3')
    p.add_argument('--dataset',type=Path,default=DEFAULT)
    p.add_argument('--extension',type=Path,help='追加独立冻结的事件，需要完整快照映射')
    p.add_argument('--output',type=Path)
    p.add_argument('--compare',type=Path,help='JSON 快照映射，键为评测组名，值为事件 ID 到快照 ID 的映射')
    args=p.parse_args()
    data=args.dataset.read_bytes()
    digest=hashlib.sha256(data).hexdigest()
    dataset=json.loads(data)
    versions={v:{e['id']:e['snapshots'][v] for e in dataset['events']} for v in dataset['events'][0]['snapshots']}
    if args.extension:
        extra=args.extension.read_bytes()
        dataset['events'].extend(json.loads(extra)['events'])
        dataset['version']+=' + '+json.loads(extra)['version']
        digest+=' / '+hashlib.sha256(extra).hexdigest()
        versions={}
        if not args.compare:p.error('--extension 需要 --compare')
    if args.compare:
        versions.update(json.loads(args.compare.read_text(encoding='utf8')))
    with closing(sqlite3.connect(args.db.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        report=score(db,dataset,versions)
    markdown=render(dataset,report,digest)
    if args.output:
        args.output.mkdir(exist_ok=True,parents=True)
        (args.output/'results.md').write_text(markdown,encoding='utf8')
        (args.output/'results.json').write_text(json.dumps(dict(sha256=digest,groups=report),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    else:
        print(markdown)


if __name__=='__main__':
    main()
