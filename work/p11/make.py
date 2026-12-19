from info import *
from pathlib import Path
import hashlib
dest=Path('benchmarks/facts')
def write(name,x):
 (dest/(name+'.json')).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
write('mapping',ids)
core={
'launch':[
 ('time',4,'2026年12月16日11时21分','北京时间2026年12月16日11时21分发射'),
 ('orbit',4,'卫星顺利进入预定轨道','两颗卫星进入预定轨道'),
 ('payload',1,'中国移动03星、泰景六号','载荷为中国移动03星和泰景六号'),
 ('altitude',1,'530公里高度','目标轨道高度530公里'),
 ('inclination',1,'倾角为55度','轨道倾角55度'),
 ('license',18,'颁发了空间无线电台执照','无线电管理部门颁发空间无线电台执照')],
'rates':[
 ('increase',15,'by 1/4 percentage point','目标区间上调25个基点'),
 ('range',15,'to 4 to 4-1/4 percent','调整后目标区间4%至4.25%'),
 ('vote',15,'12-0 vote','声明获全票通过'),
 ('reserves',15,'maintaining ample reserves','延续充足准备金政策'),
 ('interest',11,'reserve balances to 4.15 percent','准备金利率提高至4.15%'),
 ('effective',11,'effective December 10, 2026','准备金利率调整12月10日生效')],
'rights':[
 ('reported',18,'2030 and 2034, according to several media reports','据报道奈飞取得2030及2034男足世界杯美国转播权，保留消息属性'),
 ('fox',18,'we will not retain the rights','Fox 表示已被告知不再保有转播权'),
 ('price',18,'a source told Variety','Variety 消息人士称两届价格接近40亿美元'),
 ('netflix',18,'Reps for Netflix and FIFA have declined to comment','奈飞代表拒绝评论'),
 ('fifa',18,'Reps for Netflix and FIFA have declined to comment','国际足联代表拒绝评论'),
 ('unannounced',20,'not been officially announced yet','CNN 报道时交易尚未正式宣布')],
'climate':[
 ('threshold',9,'first month on record with a global average temperature more than 2°C','C3S 称首次单月全球均温超过工业化前水平2°C'),
 ('anomaly',9,'2.05°C above the 1850-1900 November average','C3S 以1850至1900年同期为基准，偏高2.05°C'),
 ('season',0,'September–November, was also record-warm','NOAA 称9至11月全球均温创同期新高'),
 ('ocean',0,'ocean surface temperature tied the all-time high','NOAA 称海洋表面温度追平历史最高值'),
 ('land',0,'land surface temperature was record-high','NOAA 称陆地表面温度创纪录'),
 ('nino',0,'El Niño conditions persisted','NOAA 称厄尔尼诺持续')],
'regulatory':[
 ('approval',4,'approved Foundayo (orforglipron) to treat Type 2 diabetes','据报道 FDA 批准该药用于2型糖尿病'),
 ('date',0,'On December 11, 2026, the FDA approved','报道的审批日期为2026年12月11日'),
 ('adults',0,'adults with type 2 diabetes','报道的适用人群为成人2型糖尿病患者'),
 ('pill',4,'a once-a-day pill','报道的剂型及频次为每日一次口服片剂'),
 ('prior',4,'already approved to treat overweight and obesity','此前已获批用于超重及肥胖'),
 ('population',4,'more than 6,000 people','据报道相关研究共涉及超过六千人')],
'tech':[
 ('models',1,'announcing Gemini Live 1 and Gemini Live Duplex 1','发布两款 Live 模型，须点明型号'),
 ('duplex',1,'see, listen, and talk at once','Duplex 1 支持同时看、听、说'),
 ('studio',1,'try Gemini Live 1 and Gemini Live Duplex 1 in Google AI Studio','两款模型可在 Google AI Studio 试用'),
 ('cache',1,'95% discount on cached input tokens','缓存输入 token 价格优惠95%'),
 ('benchmark',1,'88.4% average','Duplex 1 在 Full-Duplex-Bench v1.5 平均88.4%'),
 ('completion',1,'task completion rate to 88.0%','Live 1 在 Tau-Bench 3.0 Voice 任务完成率为88.0%')]}
# Source-level pair annotations, separate from document inventory.
pairs={
'launch':[(1,3,'same','相同发布正文及发射参数'),(1,16,'same','均复述发射企业公告'),(1,14,'same','报道明确归因发射企业')],
'rates':[(7,16,'same','同一机构同稿'),(11,15,'same','同一政策决定的发布链')],
'rights':[(9,18,'same','同引 Fox 声明'),(18,19,'unknown','匿名交易消息无法排除共同上游'),(19,20,'unknown','交易信息来源身份不完全公开')],
'climate':[(5,6,'same','全文相同'),(9,5,'same','同一气候服务机构的公报')],
'tech':[(1,9,'same','转载同一发布文章'),(1,7,'same','同一发布稿'),(1,12,'same','同一产品发布团队')],
'regulatory':[(0,4,'same','批准行为共同来自监管决定，限该项主张')]}
# Concept tags reflect propositions, not text found only in supporting articles.
labels={
'launch':['success','low','second','time location center','orbit','flight','location orbit','year','payload orbit','first','payload orbit ship','orbit altitude inclination','low second','year','location center success','-'],
'rates':['conference','meeting','increase vote','guidance','chair','basis','statement','reserves','increase vote range','increase range','inflation goal','-'],
'rights':['-','netflix','fifa','-','-','fifa_wait','netflix_wait','loss tenure','-','!','fox loss','women','-','reported canada','public_n','public_f','reported','netflix','fifa','prior_fee','spain','loss','past','-','future','fox loss english','-','!','?','-','languages','-'],
'climate':[], 'tech':['~']*4,'regulatory':['~']*28}
notes={('rights',9):'把尚未正式公布的媒体消息表述为确定交易',('rights',27):'涨幅有据，但把尚未正式确认的交易作为确定前提',('rights',28):'引文是对订阅档位的预期，误列为已发生事实'}
base={'launch':'5e3adc5b4ff5422caf131f29da620ffa','rates':'7ad5d372f12f49848c4409bd34dbfcd6','rights':'7b0937ea8b7a457d93d2934740ef4ecd'}
con=sqlite3.connect('file:research.sqlite3?mode=ro',uri=True)
def digest(f):
 return hashlib.sha256(json.dumps([f['kind'],f['proposition'],sorted((s['claim']['version_id'],s['claim']['start'],s['claim']['end'],s['claim']['quote']) for s in f['supports'])],ensure_ascii=False).encode()).hexdigest()
out=[];reviews={}
for k,b in events.items():
 docs=b['versions']; ev=dict(id=k,topic=db.execute('select q from searches where search_id=?',(ids[k],)).fetchone()[0],core=[],pairs=[])
 for name,i,anchor,claim in core[k]:
  d=docs[i];assert anchor in d['text'],(name,anchor)
  ev['core'].append(dict(id=name,claim=claim,url=d.get('read_url') or d['url'],anchor=anchor))
 for i,j,target,why in pairs[k]:
  ev['pairs'].append(dict(left=docs[i]['version_id'],right=docs[j]['version_id'],label=target,basis=why))
 if k in base:
  old=json.loads(con.execute('select members from search_snapshots where snapshot_id=?',(base[k],)).fetchone()[0])
  ev['baseline']=dict(snapshot=base[k],propositions=[x['proposition'] for x in old['facts']])
 out.append(ev)
 records=[]
 for i,(f,t) in enumerate(zip(b['facts'],labels[k],strict=True)):
  grade={'-':'opinion','!':'overstated','?':'prediction','~':'incomplete'}.get(t,'supported')
  records.append(dict(key=digest(f),text=f['proposition'],grade=grade,atoms=t.split() if grade=='supported' else [],note=notes.get((k,i),'缺少指标和对象，孤立百分比不可核验' if t=='~' else '')))
 reviews[k]=records
write('v1',dict(version='1.0',events=out))
write('reviews',reviews)
stages={}
for ev in out:
 k=ev['id']
 ev['window']=list(map(json.loads,[db.execute('select checkpoint from searches where search_id=?',(ids[k],)).fetchone()[0]]))[0]['plan']['window']
 for pair in ev['pairs']:
  for key in ('left','right'):
   pair[key+'_url']=next(d['url'] for d in events[k]['versions'] if d['version_id']==pair[key])
 if k in base:
  second=con.execute("select snapshot_id,members from search_snapshots join searches using(search_id) where parent_snapshot=? and stage='证据缺口补检' and json_extract(members,'$.partial')=0",(base[k],)).fetchall()
  assert len(second)==1
  stages[k]=dict(snapshot=second[0][0],labels={f['proposition']:f.get('change','') for f in json.loads(second[0][1])['facts']})
 for r,f in zip(reviews[k],events[k]['facts']):
  # Audited semantic groups at the input of merging. Preserve distinct added qualifiers.
  if r['grade']=='supported':
   r['groups']=['+'.join(sorted(r['atoms']))]*len(f['supports'])
  else:r['groups']=[]
  if k=='launch' and 'first' in r['atoms']:r['groups']=['first_interval','first_location','first_interval']
  if k=='rights' and 'women' in r['atoms']:r['groups']=['women_us','women_unspecified']
  if k=='launch' and 'success' in r['atoms'] and len(f['supports'])>1:r['groups']=['success_time','success_location','success','success_location','success_location']
  if k=='rights' and 'future' in r['atoms']:r['groups']=['reported']
  if k=='rights' and r['atoms']==['future']:r['atoms']=['reported']
  if k=='rights' and r['atoms']==['fox','loss','english']:r['atoms']=['fox','loss','english']
write('reviews',reviews)
write('v1',dict(version='1.0',events=out))
write('stages',stages)
