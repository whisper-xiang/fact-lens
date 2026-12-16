from pathlib import Path
p=Path('index.html')
s=p.read_text()
css="""
#outline{border-top:1px solid var(--line);margin-top:15px;padding:15px 0 6px}
#outline-list{counter-reset:chapter}
.chapter-edit{display:flex;align-items:center;margin:5px 0;gap:4px;counter-increment:chapter}
.chapter-edit:before{content:counter(chapter,decimal-leading-zero);font:13px var(--serif);color:var(--walnut);width:24px}
.chapter-edit input{min-width:0;font-size:15px;background:var(--ink-wash);border-radius:7px;padding:8px}
.chapter-edit input:focus{box-shadow:0 0 0 1px var(--walnut)}
.chapter-edit button{font-size:16px;padding:5px 8px}
.chapter-edit button:disabled{cursor:default;opacity:.3}
.reader nav{max-height:calc(100vh - 44px);overflow:auto;scrollbar-width:thin}
.reader nav a{padding:6px 0}
.appendix{overflow-x:auto;font:14px/1.7 var(--sans)}
.appendix table{width:100%;border-collapse:collapse;min-width:390px;text-align:left}
.appendix td,.appendix th{vertical-align:top;border-bottom:1px solid var(--line);padding:10px}
.appendix th{background:var(--mist-wash);font-size:13px}
.appendix td:first-child{width:30%;color:var(--walnut)}
article h3{margin:22px 0 10px;color:var(--walnut);font-size:17px}
article .lead{font-size:19px;line-height:1.9;padding-bottom:20px;border-bottom:1px solid var(--line)}
article .reading-note{font:13px/1.8 var(--sans)}
@media(max-width:1220px){.reader nav{max-height:none}}
@media(max-width:760px){.chapter-edit button{padding:5px}.reader article{padding:18px}.reader article p{font-size:17px}.reader nav a{display:inline-block;margin-right:12px}}
"""
s=s.replace('</style>',css+'</style>')
s=s.replace('<option selected>深度研究 · 中英双搜</option>','<option selected>深度研究 · 专题长文</option>')
s=s.replace('<button class="primary push" id="go">生成报告　→</button></div></form>','''<button id="plan" type="button" hidden onclick="previewPlan()">先编辑目录</button><button class="primary push" id="go">生成报告　→</button></div>
<div id="outline" hidden><div class="flex"><b>写作目录</b><small>可修改章名和顺序，摘要及附录自动生成</small><button type="button" class="push" onclick="discardPlan()">恢复自动规划</button></div>
<div id="outline-list"></div><div class="flex"><button type="button" id="add" onclick="addChapter()">＋ 添加章节</button><small id="outline-count"></small></div></div></form>''')
s=s.replace('深度研究最多发起 9 次模型请求，含最多两轮联网；按实际用量计费。','<span id="cost">专题长文默认 8 章，最多 40 次模型请求，含分章联网。预览目录另用 1 次，按实际用量计费。</span>')
s=s.replace("function label(){$('go').textContent=", """function label(){
 const deep=config.ark&&$('paste').hidden&&$('depth').selectedIndex===1
 $('plan').hidden=!deep||!$('outline').hidden
 $('cost').hidden=!deep
 if(!$('outline').hidden){$('go').textContent='按目录研究 →';return}
 $('go').textContent=""")
s=s.replace("function toggle(){let","function toggle(){discardPlan();let")
pos=s.index('let saved=')
s=s[:pos]+r"""
let planRequest=0
function discardPlan(){
 planRequest++
 $('plan').disabled=false
 $('outline-list').replaceChildren()
 $('outline').hidden=true
 label()
}
$('query').addEventListener('input',()=>{discardPlan();$('status').textContent=''})
$('depth').onchange=()=>{discardPlan();$('status').textContent=''}
function updatePlan(){
 const list=[...$('outline-list').children],n=list.length
 list.forEach((row,i)=>{
  row.querySelector('input').setAttribute('aria-label','第 '+(i+1)+' 章标题')
  const [up,down,del]=row.querySelectorAll('button')
  up.disabled=i===0;down.disabled=i===n-1;del.disabled=n<=2
 })
 $('add').disabled=n>=10
 $('outline-count').textContent=n+' 章 · 本次研究最多 '+(7+3*n+Math.ceil((n*10+1)/10))+' 次模型请求'
}
function addChapter(value=''){
 const list=$('outline-list')
 if(list.children.length>=10)return
 const row=document.createElement('div')
 row.className='chapter-edit'
 row.innerHTML='<input maxlength="60" required placeholder="输入章名"><button type="button" aria-label="上移">↑</button><button type="button" aria-label="下移">↓</button><button type="button" aria-label="删除章节">×</button>'
 row.querySelector('input').value=value
 const [up,down,del]=row.querySelectorAll('button')
 up.onclick=()=>{list.insertBefore(row,row.previousElementSibling);updatePlan()}
 down.onclick=()=>{list.insertBefore(row.nextElementSibling,row);updatePlan()}
 del.onclick=()=>{row.remove();updatePlan()}
 list.append(row);updatePlan()
 if(!value)row.querySelector('input').focus()
}
async function previewPlan(){
 const q=$('query').value.trim()
 if(!q||busy)return $('query').focus()
 const ticket=++planRequest
 $('plan').disabled=true
 $('status').textContent='正在拟定目录，尚未启动全文研究…'
 try{
  const res=await fetch('/outline',{method:'POST',body:JSON.stringify({q})})
  if(!res.ok)throw Error()
  const x=await res.json()
  if(ticket!==planRequest)return
  $('outline').hidden=false
  x.questions.forEach(t=>addChapter(t.title))
  $('status').textContent=x.warning||''
  label()
 }catch{if(ticket===planRequest)$('status').textContent='目录生成失败，请检查本地服务。'}
 finally{if(ticket===planRequest)$('plan').disabled=false}
}
""" +s[pos:]
s=s.replace("function reset(){watch++;","function reset(){discardPlan();watch++;").replace("function show(x){watch++;","function show(x){discardPlan();watch++;")
s=s.replace("const PHASES=['规划问题','检索证据','分章撰写','统稿','审稿']", "const PHASES=['规划问题','检索证据','分章撰写','全文审读','事实审稿','研究附录']")
s=s.replace(' if(/审稿|引文与数据/.test(text))',""" if(/研究附录/.test(text))return 5
 if(/读者审稿/.test(text))return 3
 if(/审稿|引文与数据/.test(text))""")
s=s.replace("if(/检索|收录|对照|追踪|缺口/", "if(/专题目录|检索|收录|对照|追踪|缺口/")
s=s.replace("let gap=x.rounds[0]?.gaps?.[i]","let gap=x.formatVersion?'':x.rounds[0]?.gaps?.[i]")
s=s.replace("    (q.alternatives.length?", """    (q.title?'<p><b>'+esc(q.title)+'</b><br>检索 · '+esc([q.query,q.english].filter(Boolean).join(' / '))+'<br>找到 '+q.hits.length+' 份，新增 '+q.added+' 份　'+esc(q.errors.join(' · '))+'</p>':'')+
    (q.alternatives.length?""")
s=s.replace(" (a.beforeEdit?", """ (a.removed?.length?'<div class="proof">移出的句子　'+esc(a.removed.join(''))+'</div>':'')+
 (a.beforeEdit?""")
s=s.replace("function report(){",r"""
const appendixTitles=['附录 A：关键数据及复算过程','附录 B：研究方法对照表','附录 C：尚未解决的证据缺口']
const chapterNo='一二三四五六七八九十'
function chapterHeading(i,t){
 if(!cur.formatVersion)return t
 const task=cur.questions.findIndex(q=>q.chapter===i)
 return chapterNo[task<0?i:task]+'、'+t
}
function paperTables(md=false){
 const a=cur.appendices
 if(!a)return ''
 const heading=(n,t)=>md?'\n## '+t+'\n':'<h2 id="appendix-'+n+'">'+esc(t)+'</h2>'
 const note=t=>md?'\n'+t+'\n':'<p class="reading-note">'+esc(t)+'</p>'
 function table(head,items,empty){
  if(!items?.length)return note(empty)
  const matrix=items.map(r=>{
   const cells=r.cells.map(t=>md?String(t).replaceAll('|','\\|').replaceAll('\n',' '):esc(t))
   const ids=new Map()
   for(const i of r.rows)for(const [j] of cur.rows[i].e)if(!ids.has(j))ids.set(j,i)
   for(const [j,i] of ids)cells[cells.length-1]+=md?' ['+(j+1)+']':'<button class="ref" onclick="locate('+i+','+j+')">['+(j+1)+']</button>'
   return cells
  })
  if(md)return '\n'+[head,head.map(()=>'---'),...matrix].map(r=>'| '+r.join(' | ')+' |').join('\n')+'\n'
  return '<div class="appendix"><table><thead><tr>'+head.map(t=>'<th>'+esc(t)+'</th>').join('')+'</tr></thead><tbody>'+
    matrix.map(r=>'<tr>'+r.map(t=>'<td>'+t+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
 }
 return heading(0,appendixTitles[0])+table(['时期与指标','材料中的数值'],a.data,'尚未提取到可定位的关键数据。')+
 table(['核算项目','复算过程'],a.calculations,'没有足够的同口径数值可作复算。')+
 (a.calculations.length?note('复算仅核对列出的算式，需结合原作判断指标是否可比。'):'')+
 (a.timeline.length?table(['时间','转折点','影响'],a.timeline):'')+
 heading(1,appendixTitles[1])+table(['研究方法','衡量对象','关键假定与局限'],a.methods,'目前的证据不足以对照研究方法。')+
 heading(2,appendixTitles[2])+table(['章节','仍待查明'],a.gaps,'本次没有记录具体缺口，仍需核对关键结论。')
}
function readerNotes(x){
 const r=x.readerCheck
 return '<div class="panel"><h2>全文读者审稿</h2><p>'+esc(r.completed?r.takeaway:'本次未完成全文审读')+'</p>'+
 '<small>以普通读者视角检查术语、机制、数字含义和章节衔接。下方记录统稿改动，最终版本以事实审稿为准。</small></div>'+
 r.changes.map(c=>'<details><summary>第 '+(c.chapter+1)+' 章　'+esc(c.reason)+'</summary><div class="proof"><b>改写前</b><p>'+esc(c.before)+'</p><b>改写后</b><p>'+esc(c.after)+'</p></div></details>').join('')+
 r.issues.map(t=>'<p class="brief">'+esc(t)+'</p>').join('')
}
function report(){""")
s=s.replace("'+c.map(([t],i)=>'<a href=\"#ch'+i+'\">'+(i+1)+'　'+esc(t)+'</a>').join('')+'<a href=\"#refs", """'+
 (cur.rows[0]?.part==='intro'?'<a href="#intro">摘要与核心发现</a>':'')+
 c.map(([t],i)=>'<a href="#ch'+i+'">'+esc(cur.formatVersion?chapterHeading(i,t):(i+1)+'　'+t)+'</a>').join('')+
 (cur.appendices?appendixTitles.map((t,i)=>'<a href="#appendix-'+i+'">'+esc(t)+'</a>').join(''):'')+'<a href="#refs""")
s=s.replace("+'\">'+esc(t)+'</h2>':''", "+'\">'+esc(chapterHeading(i,t))+'</h2>':''")
s=s.replace("part==='intro'?'<h3>核心发现</h3>'","part==='intro'?'<h2 id=\"intro\">'+(cur.formatVersion?'摘要与核心发现':'核心发现')+'</h2>'")
s=s.replace(":'<h3>综合结论</h3>':heading)",":'<h3>综合结论</h3>':heading)")
s=s.replace(":heading)+'<p>'+((cur.stats", """:heading)+(part==='intro'?'<p class="lead">':'<p>')+((cur.stats""")
s=s.replace(" '</article><div id=\"refs", " paperTables()+'</article><div id=\"refs")
s=s.replace("function markdown(){\n let md='# '+cur.q","function markdownText(){\n let md='# '+(cur.reportTitle||cur.q)").replace('for(let [t,ps] of cur.chapters){','for(let [ci,[t,ps]] of cur.chapters.entries()){')
s=s.replace("part==='intro'?'\\n## 核心发现\\n'", "part==='intro'?(cur.formatVersion?'\\n## 摘要与核心发现\\n':'\\n## 核心发现\\n')")
s=s.replace("md+='\\n## '+t+'\\n';heading=false","md+='\\n## '+chapterHeading(ci,t)+'\\n';heading=false")
s=s.replace(" if(cur.stats){\n   md+=", " if(cur.appendices)md+=paperTables(true)\n else if(cur.stats){\n   md+=")
s=s.replace(" let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([md]", """ return md
}
function markdown(){
 const md=markdownText()
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([md]""")
s=s.replace("if(cur.facts)groups=", "if(cur.readerCheck)groups['读者审稿']=cur.readerCheck.changes\nif(cur.facts)groups=")
s=s.replace("'<div class=\"flex report\"><h2>'+esc(q)", "'<div class=\"flex report\"><h2>'+esc(cur.reportTitle||q)")
s=s.replace("if(tab==='原子事实'){","if(tab==='读者审稿'){$('out').insertAdjacentHTML('beforeend',readerNotes(cur));return}if(tab==='原子事实'){")
s=s.replace(" if(flagged.length)summary+=", """ if(cur.formatVersion){
  const lost=cur.questions.filter(t=>t.chapter===null)
  summary='<details><summary>研究记录 · '+cur.stats.chars+' 字　'+cur.stats.used+' 份引用　'+flagged.length+' 段需复核</summary>'+summary+'</details>'
  if(lost.length)summary+='<p class="brief">证据不足或写作未完成，缺少 '+esc(lost.map(t=>t.title).join('、'))+'。详见附录 C。</p>'
 }
 if(flagged.length)summary+=""")
s=s.replace("  const job=await (await fetch('/jobs',{method:'POST',body:JSON.stringify({q})})).json()", """  const outline=$('outline').hidden?null:Array.from($('outline-list').querySelectorAll('input'),el=>el.value.trim())
  if(outline&&(outline.some(t=>!t)||new Set(outline).size!==outline.length))return $('status').textContent='请填写不同的章名。'
  const job=await (await fetch('/jobs',{method:'POST',body:JSON.stringify({q,outline})})).json()""")
s=s.replace("  clearInterval(ticker);await refresh();", "  discardPlan();clearInterval(ticker);await refresh();")
p.write_text(s)
