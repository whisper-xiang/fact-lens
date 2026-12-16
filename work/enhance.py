from pathlib import Path
p=Path('FactLens/index.html')
s=p.read_text()
s=s.replace('</style>','''.overview{display:flex;gap:8px 22px;align-items:center;flex-wrap:wrap;color:#494d75;background:#eeeffb;padding:14px 20px;border-radius:12px;margin:12px 0;font-size:13px}
.study h2{margin:8px 0 18px}.study p,.study li{color:#4c5365;line-height:1.9}.study button{background:#efeefe;color:#4338c5}
.excerpt{max-height:43vh;overflow:auto;line-height:1.9}.excerpt blockquote{padding-left:10px}
.saved{display:flex;align-items:center}.saved button:first-child{min-width:0}.saved button:last-child{width:26px!important;padding:4px;color:#74798a}
#hist button small{display:block}#refs .selected{scroll-margin-top:72px}.brief{color:#64512d;background:#fff7e6;padding:12px 14px;border-radius:10px;margin:12px 0}
@media(max-width:760px){.saved{flex-shrink:0}}
</style>''')
s=s.replace('function nav(){',Path('work/research_ui').read_text()+'''function nav(){''')
s=s.replace("$('hist').innerHTML=historyList.map", """$('hist').innerHTML=saved.map((j,i)=>'<div class="saved"><button onclick="openRun(saved['+i+'].id)">'+esc(j.q)+'<small>'+esc(j.created.slice(5,16).replace('T',' '))+' · '+(j.state==='done'?'深度研究':j.state==='running'?'研究中':'已中断')+'</small></button>'+(j.state==='running'?'':'<button aria-label="删除研究" onclick="removeRun(saved['+i+'].id)">×</button>')+'</div>').join('')+historyList.map""")
s=s.replace('function reset(){cur','function reset(){watch++;cur').replace('function show(x){','function show(x){watch++;').replace('function help(){','function help(){watch++;')
s=s.replace('历史仅存此浏览器，最多 10 份。','深度报告和证据存于本机 SQLite，可从侧栏逐条删除。快速检索记录仅存此浏览器，最多 10 份。').replace('清除历史记录','清除浏览器历史').replace('清除本机研究记录','清除浏览器历史')
s=s.replace('深度研究 · 中英双搜','深度研究 · 中英双搜').replace('id="status" role','id="status" role')
s=s.replace('<div id="status"', '<small>深度研究最多发起 9 次模型请求，含最多两轮联网；按实际用量计费。导入材料只发送给模型。</small><div id="status"')
s=s.replace("let c=cur.chapters","let c=cur.chapters,ri=-1")
s=s.replace("ps.map(([body,ids])=>'<p>'+esc(body)+ids.map(j=>'<button class=\"ref\" onclick=\"cite('+j+')\">['+(j+1)+']</button>').join('')+'</p>').join('')","""ps.map(([body,ids])=>{
 ri++
 return '<p>'+esc(body)+ids.map(j=>'<button class="ref" onclick="'+(cur.stats?'locate('+ri+','+j+')':'cite('+j+')')+'">['+(j+1)+']</button>').join('')+'</p>'
 }).join('')""")
s=s.replace("if(cur.compare)groups", """if(cur.stats){
 groups={'研究报告':cur.chapters,'研究问题':cur.questions,'证据对照':rows,'审稿记录':cur.review,'全部':rows}
}
if(cur.compare)groups""")
s=s.replace("if(tab==='研究报告'){$('out').insertAdjacentHTML('beforeend',report());return}", """if(['研究问题','证据对照','审稿记录'].includes(tab)){$('out').insertAdjacentHTML('beforeend',studyView());return}
if(tab==='研究报告'){
 let summary=cur.stats?'<div class="overview">选读 '+cur.stats.read+' 份 · 引用 '+cur.stats.used+' 份 · 正文或 PDF 节选 '+cur.stats.bodyUsed+' 份 · 英文库引用 '+cur.stats.englishUsed+' 份<button onclick="tab=\'审稿记录\';draw()">查看审稿 →</button></div>':''
 if(cur.stats&&!cur.stats.bodyUsed)summary+='<div class="brief">本次没有引用直接读取的网页正文或 PDF。请核对原始文献后再使用关键数字。</div>'
 $('out').insertAdjacentHTML('beforeend',summary+report());return}""".replace("tab='审稿记录'","tab=&quot;审稿记录&quot;"))
s=s.replace('let res=await fetch(\'/search\'',"""if(config.ark&&!paste&&$('depth').selectedIndex){
  const job=await (await fetch('/jobs',{method:'POST',body:JSON.stringify({q})})).json()
  if(job.state==='busy'){$('status').textContent='已有深度研究正在运行，点击侧栏查看。';await refresh();return}
  if(!job.id)throw Error()
  await refresh();await openRun(job.id);return
}
let res=await fetch('/search'""")
s=s.replace('nav();reset();if(location.hash','nav();reset();refresh();if(location.hash').replace("nav();reset();if(['#essay'","nav();reset();refresh();if(['#essay'")
s=s.replace(" md+='\\n## 参考资料", """ if(cur.stats){
   md+='\\n## 研究范围与局限\\n选读 '+cur.stats.read+' 份，直接引用网页正文或 PDF 节选 '+cur.stats.bodyUsed+' 份。\\n'
   for(const q of cur.questions)if(q.missing)md+='\\n- '+q.question+'　'+q.missing+'\\n'
   md+='\\n模型复核结果　'+Object.entries(cur.stats.decisions).map(([a,b])=>a+' '+b).join('，')+'\\n'
 }
 md+='\\n## 参考资料""")
p.write_text(s)
