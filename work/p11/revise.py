from pathlib import Path
p=Path('scripts/benchmark_facts.py')
s=p.read_text().replace('from factlens.search import origincoverage, steps','from factlens.search import origincoverage, provenance').replace("    spans = sorted((s['claim']['version_id'], s['claim']['start'], s['claim']['end'],\n                    s['claim']['quote']) for s in f['supports'])","    spans = [[s['claim'].get(k) for k in ('version_id','start','end','quote','statement')]\n             for s in f['supports']]")
i=s.index('def evaluate(')
s=s[:i]+'''def run_control(case):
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


'''+s[i:]
s=s.replace("        m['located'] += sum(spans)", """        m['located'] += sum(spans)
        m['whole_doc'] += sum(ok and s['claim']['quote']==docs[s['claim']['version_id']]['text']
                              for ok,s in zip(spans,f['supports']))""")
s=s.replace("                         change=f.get('change',''),located=len", "                         change=f.get('change',''),located=len")
s=s.replace("                         change=f.get('change',''),located=sum(spans),links=len(spans)))","""                         change=f.get('change',''),located=sum(spans),links=len(spans),
                         evidence=[dict(url=docs.get(s['claim']['version_id'],{}).get('url',''),
                                        start=s['claim']['start'],end=s['claim']['end'],
                                        statement=s['claim'].get('statement','')[:250],
                                        group=r['groups'][i] if good else None)
                                   for i,s in enumerate(f['supports'])]))""")
s=s.replace("        for r in rows:\n            if r['text'] in before:", """        detected=set()
        for r in rows:
            if r['text'] in before:""")
s=s.replace("            for view,flag in flags.items():", """            if flags['final']:
                detected.update(delta)
            for view,flag in flags.items():""")
s=s.replace("    pairkeys=set()", """        m['delta_distinct'] += len(set(mentions)-known)
        m['delta_found'] += len(detected)
    pairkeys=set()""")
s=s.replace("    for e in report['events']:\n        lines +=", """    lines += ['',f"最终新增标签覆盖的不同原子含义 {ratio(m['delta_found'],m['delta_distinct'])}。全文作为引文 {m['whole_doc']} 条。",'',
              '### 独立性对照实验','',
              '以下合成样本不计入六事件分数，验证给定采集记录时的线索判断。','']
    for c in report['controls']:
        lines.append(f"- {c['basis']}。预期 {c['label']}，实际 {c['result']}。")
    for e in report['events']:
        lines +=""")
s=s.replace("('v1','mapping','reviews','stages')","('v1','mapping','reviews','stages','controls')").replace("report=dict(inputs=hashes,events=[])","report=dict(inputs=hashes,events=[],controls=[run_control(c) for c in data['controls']])")
s=s.replace("        args.prepare.open('x',encoding='utf8').write(json.dumps(pending,ensure_ascii=False,indent=2))","        with args.prepare.open('x',encoding='utf8') as stream:\n            json.dump(pending,stream,ensure_ascii=False,indent=2)")
p.write_text(s)
