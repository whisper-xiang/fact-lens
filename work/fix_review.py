from pathlib import Path
p=Path('report.py')
s=p.read_text().replace('最多改12段','最多改4段，改写每段控制在180字以内').replace('200至350字','150至230字').replace('drafts=drafts),8500','drafts=drafts),4200')
a=s.index('def read_through')
s=s[:a]+'''def screen_stories(x):
    """Do not propagate a character invented in a planning prompt into sourced prose."""
    x['screened']=[]
    for section in x['drafts']:
        accepted=[]
        for row in section['paragraphs']:
            quotes=' '.join(t for _,t in row['e'])
            kept=[]
            discarded=[]
            for line in re.split(r'(?<=[。！？])',row['body']):
                unsupported=any(m not in quotes for m in re.findall(
                    r'[一-鿿](?:老汉|大爷|大娘|大伯|阿姨|大叔)|(?:他|她)记得|学费|原始家计账簿|[一-鿿]家的(?:儿子|孙子|曾孙)',line))
                if unsupported or (discarded and re.match(r'他|她|这意味着|若以|依据|对这家|这一家',line)):
                    discarded.append(line)
                else:kept.append(line)
            if discarded:
                x['screened'].append(dict(chapter=section['index'],removed=discarded))
                body=''.join(kept).strip()
                if len(body)<18:continue
                row.update(body=body,text=body)
            accepted.append(row)
        section['paragraphs']=accepted


''' + s[a:]
s=s.replace("    sections=x['drafts']\n    rows=", "    screen_stories(x)\n    sections=x['drafts']\n    rows=")
s=s.replace("    checks={}\n    docs=x['docs']", """    checks={}
    docs=x['docs']""")
s=s.replace("    def batch(first):\n", """    pending=[]
    for i,p in enumerate(rows):
        prior=p.pop('_checked',None)
        if prior and not p.get('beforeEdit'):
            checks[i]=prior
        else:pending.append(i)
    def batch(indices):
""").replace('for i,p in enumerate(rows[first:first+10],first)]','for i in indices for p in [rows[i]]]').replace('first<=int(c[\'id\'])<first+len(inputs)',"int(c['id']) in indices").replace('pool.submit(batch,i) for i in range(0,len(rows),10)','pool.submit(batch,pending[i:i+10]) for i in range(0,len(pending),10)')
a=s.index("    for pair in items('comparisons'):")
b=s.index('    for name,target',a)
s=s[:a]+'''    # Arithmetic on like-for-like rates with the same stated period and source
    # paragraph. Never subtract two amounts on the basis of unit alone.
    for a,(la,v,u,i) in pairs.items():
        for b,(lb,w,z,j) in pairs.items():
            if b<=a or i!=j or u not in ('%','％') or z not in ('%','％'):continue
            years=re.findall(r'\\d{4}',la)
            if not years or years!=re.findall(r'\\d{4}',lb):continue
            if not any(all(re.search(term,label) for label in [la,lb]) for term in
                       ('生产率','价格|零售价|收购价','工资','销售额','产量')):continue
            if ('生产率' in la)!=('生产率' in lb):continue
            high,low=sorted([Decimal(v),Decimal(w)],reverse=True)
            math.append(dict(cells=[la+' 与 '+lb,f'{high}% − {low}% = {high-low} 个百分点'],rows=[i]))
''' + s[b:]
s=s.replace('"comparisons":[{"left":0,"right":1,"basis":"同年不同方法的估算差额"}],','').replace('comparisons的left和right是values数组从0起的下标，仅允许相同单位、对象、时期且具可比性的两种估算，不能强凑。','优先选同一时期两类商品的价格涨幅，label写出起止年份及对象。')
s=s.replace("    if inputs:\n        try:tables=", "    if inputs:\n        try:tables=")
s=s.replace("    read_through(x,notify)\n    checkpoint(x)", "    read_through(x,notify)\n    checkpoint(x)")
p.write_text(s)
