import json,jobs,datetime,research
x=json.load(open('work/deep_report.json'))
x['notes']=['实测复盘：两轮公开检索后，单独补入问题规划与英文库材料。初次自动规划和缺口分析未成功。','对照原文校订了测算口径和制度解释。']
x['edition']='豆包分章研究 · 复测后校订版'
for a in x['review']:
    if a['row'] is not None:a['candidate']=x['rows'][a['row']]['body']
for q in x['questions']:
    q['alternatives']=[]
x['questions'][0]['question']='工农剪刀差是价格变化，还是价值转移？'
x['questions'][1]['question']='收购制度和工业化政策怎样影响价格？'
x['questions'][2]['question']='为什么同一年的测算会出现两个金额？'
x['questions'][3]['question']='还有哪些因素会影响城乡收入差异？'
for j,need in enumerate(['价格指数、劳动投入和基期选择','政策变化与市场参照价格','被计算的商品范围、折合方法和单位','排除生产率和就业差异的对照证据']):
    x['questions'][j]['need']=need
def revise(i,claim,body,retain):
    r=x['rows'][i]
    a=next(s for s in x['review'] if s['row']==i)
    a.update(decision='校订',reason='实测后对照引文，重写以限定口径和归属。')
    for k in ['e','locations','pages']:r[k]=[r[k][j] for j in retain]
    r.update(body=body,text=claim,verdict='校订',reason=a['reason'])
    assert not research.numeric_flags(body,[t for _,t in r['e']])
revise(2,'模型中的权重不能直接换算为实际转移金额。','一项采用1949—1992年省级面板数据的研究，把国际贸易和农产品配额纳入模型。在该模型的估计中，农民福利的权重低于工人福利与资本积累。这里衡量的是研究者推断出的政策取舍。仅凭权重差异，无法推出每年从农业转入工业的金额，更不能断言具体哪项政策贡献最大。',[1])
revise(3,'农产品收购价格变化和收购制度改变是两个不同的观察维度。','武力指出，1979年以后，收购价上调与供给增加同时发生，集市价和收购价之比发生变化。英文研究《Peasant Grain Marketing and State Procurement》则把注意力放在交易规则上，记载了1985年统一收购向合同定购的转变。前者观察两种价格的相对变化，后者描述制度变化。要识别制度本身的效果，还得区分供给变化与收购规则各自的作用。',[0,1])
revise(4,'1982年的740亿元和288亿元对应全部农产品和商品农产品两种范围。','以1982年为例。武力转述严瑞珍的测算时提到，农业劳动力折合成工业劳动力的系数取0.45。按全部农产品计算，价格转移总额为740亿元。只考虑进入商品交换的农产品，估计值为288亿元。两者的差距首先来自计算对象。不能把差额全部归为返销，也不能把任一估计直接当作财政收入。武力另述王耕今等对1953—1978年价格偏离程度的估计，该项结果以百分比表示，和上述年度金额无法直接比较。',[0,1,3])
revise(6,'生产资料占有与就业差异提供了另一条解释路径。','刘福垣的质疑指向收入差距的成因。他提出，工农业劳动者占有的生产资料不同，农业劳动力就业也不充分，这两项因素可能解释收入差距。即使观察到城乡劳动者收入不同，也需要分别检验交易价格、资本条件和就业机会。仅有这篇摘要，尚不能判断三者各自的影响大小。',[0])
for i,q in enumerate(x['questions']):
    x['chapters'][i]=[q['question'],[[r['body'],sorted(set(j for j,_ in r['e']))] for r in x['rows'] if r['question']==i]]
    for r in x['rows']:
        if r['question']==i:r['why']=q['question']
assert all(t in x['docs'][i]['text'] for row in x['rows'] for i,t in row['e'])
x['stats']['decisions']=dict(research.Counter(a['decision'] for a in x['review']))
used={i for r in x['rows'] for i,t in r['e']}
x['stats']['used']=len(used)
x['time']=datetime.datetime.now().astimezone().isoformat()
jobs.init()
uid='4deed523958d470998cfa95d695662db'
jobs.query("INSERT OR IGNORE INTO research(id,q,created,state,stage,result) VALUES (?,?,?,'done','研究完成',?)",(uid,x['q'],x['time'],json.dumps(x,ensure_ascii=False)))
print(x['stats'])
