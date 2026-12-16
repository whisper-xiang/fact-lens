from pathlib import Path
from subprocess import check_output
import re
p=Path("FactLens/docs/样稿/工农剪刀差.md")
article=check_output(['pandoc','-f','gfm','-t','html5','--wrap=none',str(p)],text=True)
article,refs=article.split('<h2 id="参考文献">')
sources=re.findall('<a href="([^"]+)">([^<]*)</a>',refs)
assert len(sources)==9
links={v[0]:i+1 for i,v in enumerate(sources)}
def ref(m):
    i=links[m[1]]
    return f'<a class="cite" href="#r{i}" title="{m[2]}" aria-label="资料 {i} {m[2]}">{i}</a>'
article=re.sub('<a href="([^"]+)">([^<]*)</a>',ref,article)
article=article.replace('<table>','<div class="grid"><table>').replace('</table>','</table></div>')
titles=re.findall('<h2 id="([^"]*)">([^<]+)</h2>',article)
nav=''.join(f'<a href="#{t}">{title}</a>' for t,title in titles)
descriptions=['1979 年的价格调整','财政补贴的去向','估算与原文数据','制度沿革','计划交售与余粮','粮食合同定购','储蓄与工业积累','改革后的相对价格','农业与农村资金流向']
sourcesHtml=''.join(f'<a class="src" id="r{i}" href="{href}" target="_blank" rel="noopener"><span>{i:02}　{descriptions[i-1]} ↗</span>{label}</a>' for i,(href,label) in enumerate(sources,1))
article=re.sub(r'<h1 .*?</h1>','''<div class="kicker">中国经济史　 /　专题研究样稿</div><h1>工农剪刀差</h1><div class="sub">农业剩余转移的历史机制、规模争议与制度演变</div>''',article)
widget='''<figure>
<figcaption>试一试　卖掉 100 斤粮，还能买几米布？</figcaption>
<div class="mini">假设粮食卖得 110 元，拖动滑块调整今年的布价。</div>
<label for="price">布价 <b id="num">12.5</b> 元 / 米</label>
<input type="range" min="8" max="16" value="12.5" step=".1" id="price">
<div class="bars">去年 <div><i style="width:71.43%;background:#97a39c"></i></div><span>10 米</span></div>
<div class="bars">今年 <div><i id="bar" style="width:62.86%"></i></div><span id="metres">8.8 米</span></div>
<div aria-live="polite" id="diff">今年少买 12% 的布</div></figure>'''
point=article.index('<p>接下来换个问题')
article=article[:point]+widget+article[point:]
head='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>工农剪刀差 · FactLens 研究样稿</title>
<style>
*{box-sizing:border-box}html{scroll-padding-top:78px}body{margin:0;background:#fcfbf7;color:#222b2b;font-family:-apple-system,"PingFang SC",sans-serif}
header{background:#fcfbf7;position:sticky;top:0;z-index:10;border-bottom:1px solid #d8dad4}
.top,main{max-width:1480px;margin:auto;padding:0 4vw}.top{display:flex;align-items:center;gap:22px;height:62px}
.top b{font: bold 23px Georgia;color:#115648;letter-spacing:-1px}.top span{color:#747873;font-size:13px}
button{cursor:pointer;font:inherit;color:#115648;border:0;background:none;font-size:13px;margin-left:auto}a{color:inherit;text-decoration:none}
main{display:grid;grid-template-columns:190px minmax(0,720px) minmax(208px,260px);gap:4.2vw;justify-content:center;padding-top:46px;padding-bottom:100px}
aside,nav{position:sticky;align-self:start;top:95px;max-height:calc(100vh - 110px);overflow:auto;scrollbar-width:thin}
nav a{display:block;font-size:13px;line-height:1.65;color:#5e6664;padding:8px 6px 8px 12px;border-left:2px solid #e1e4de}
nav a.on,nav a:hover{color:#115648;background:#eef2ea;border-color:#227766}
h4,.kicker{margin:0 0 18px;color:#35645c;letter-spacing:2px;font-size:13px}
h1,h2,h3,.sub{font-family:"Songti SC",STSong,serif;text-wrap:balance}h1{font-size:clamp(36px,4vw,56px);margin:0;letter-spacing:2px}
.sub{font-size:clamp(18px,1.7vw,26px);margin-top:6px;line-height:1.6;color:#576059}
h2{font-size:clamp(21px,1.85vw,27px);line-height:1.5;border-top:1px solid #ccd2c9;margin:52px 0 16px;padding-top:28px}
h2:first-of-type{margin-top:28px}h3{font-size:20px;margin:32px 0 12px;color:#245548}
p,li{line-height:1.98;font-size:17px;margin:14px 0;text-align:justify}ol{padding-left:1.35em}strong{color:#144d43}
.cite{font:600 12px system-ui;color:#12695c;vertical-align:super;padding:1px 4px;background:#e8f0e9;border-radius:4px}
.cite:hover{background:#165e52;color:white}.src{display:block;border-top:1px solid #dedfd8;padding:14px 8px 15px;color:#555c5b;font-size:13px;line-height:1.65;overflow-wrap:anywhere}
.src span{color:#145846;display:block;margin-bottom:4px;font-weight:600}
.src:hover,.src.current,.src:target{background:#e6eee6;box-shadow:inset 2px 0 #217360}
table{border-collapse:collapse;min-width:500px;width:100%;line-height:1.65;font-size:14px}
.grid{overflow-x:auto;margin:20px 0}td,th{padding:12px 9px;border-bottom:1px solid #d9ded7}th{text-align:left;background:#eef2eb;color:#145846}
figure{margin:26px 0;background:#eff3ea;padding:22px 24px;font-size:14px;color:#1e473d}figcaption{font-weight:600;font-size:17px}.mini{color:#53645e;font-size:13px;margin:8px 0 18px}
input{width:100%;margin:12px 0;accent-color:#156656}
.bars{display:grid;grid-template-columns:40px 1fr 68px;align-items:center;text-align:right;gap:10px;line-height:2.1}
.bars i{display:block;background:#24775e;height:12px}#diff{font-weight:bold;margin-top:10px;text-align:right}
#back{display:none}
@media(max-width:1150px){main{grid-template-columns:minmax(0,700px) 220px}nav{display:none}}
@media(max-width:840px){main{display:block;max-width:715px;padding:32px 6vw}aside{position:static;max-height:none;margin-top:42px}p,li{font-size:16px}.top{gap:12px}#back{display:block;margin:0 0 12px;font-size:14px;padding:9px;background:#e5ede4}figure{padding:16px}}
@media print{nav,header,#back,input{display:none}main{display:block;padding:0}aside{position:static;max-height:none;overflow:visible}table{min-width:0}.src:after{content:attr(href);display:block}figure,table,.src{break-inside:avoid}h2,h3{break-after:avoid}p,li{font-size:11pt}.grid{overflow:visible}}
</style>
<header><div class="top"><b>FactLens</b><span>研究样稿　/　经济史</span><button onclick="window.print()">打印 / 保存 PDF</button></div></header>'''
js='''<script>
const get=id=>document.getElementById(id)
get('price').oninput=e=>{
const p=+e.target.value,v=110/p,d=(v-10)*10
get('num').textContent=p.toFixed(1)
get('bar').style.width=v/14*100+'%'
get('metres').textContent=+v.toFixed(2)+' 米'
get('diff').textContent=d===0?'能买到的布一样多':'今年'+(d>0?'多':'少')+'买 '+(+Math.abs(d).toFixed(1))+'% 的布'
}
const nav=[...document.querySelectorAll('nav a')],sections=[...document.querySelectorAll('h2')]
function position(){
const i=Math.max(0,sections.filter(h=>h.getBoundingClientRect().top<160).length-1)
nav.forEach((a,j)=>a.classList.toggle('on',i===j))
}
position();addEventListener('scroll',position,{passive:true})
const rail=document.querySelector('aside')
document.querySelectorAll('.cite').forEach(a=>a.onclick=e=>{
e.preventDefault()
document.querySelectorAll('.src').forEach(s=>s.classList.remove('current'))
const target=get(a.hash.substring(1))
target.classList.add('current')
if(matchMedia('(max-width:840px)').matches){
get('back').onclick=()=>{a.scrollIntoView({block:'center'});a.focus({preventScroll:true})}
target.after(get('back'));target.scrollIntoView({block:'center'})
}else{rail.scrollTop+=target.getBoundingClientRect().top-rail.getBoundingClientRect().top-24}
target.focus({preventScroll:true})
})
</script></html>'''
p.with_suffix('.html').write_text(head+'<main><nav><h4>目录</h4>'+nav+'</nav><article>'+article+'</article><aside><h4>参考文献　09</h4>'+sourcesHtml+'<button id="back">↑ 返回正文</button></aside></main>'+js)
