import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { download } from './export'

import { SeriesPanel, seriesMarkdown, type Series, type Span } from './Comparison'
type Item = {edited?:boolean;id:string; type:string; text:string; refs:Span[]}
type Study = {n:number; aliases:number[]; title:string; kind:string; url:string; card?:{authors:string[]; kind:string; items:Item[]}}
type Link = {edited?:boolean;a:string;b:string;type:string;text:string;left?:string;right?:string}
type Result = {docs:Study[]; links:Link[]; series:Series[]
  match:{available:boolean;state:string;results:Link[];diagnostics:Record<string,number>}; status:{state:string;maximum:number;used:number;detail:string}}

function Finding({item,study}:{item:Item;study:Study}) {
  return <details className="finding">
    <summary><b>{item.type}</b>{item.edited && <small> · 补注 </small>} {item.text}</summary>
    {item.refs.map(p=><blockquote key={p.pid}>
      <small className="muted">[{study.n}] {study.title} · {p.page ? '第 '+p.page+' 页 · ':''}字符 [{p.start}, {p.end})</small>
      {p.text}
    </blockquote>)}
  </details>
}

function asMarkdown(data:Result) {
  const out=['# 文献证据库','以下是根据归档片段提取的候选陈述。来源编号沿用报告，文献对照需回查原文。']
  for(const row of data.series) out.push(...seriesMarkdown(row))
  for(const link of [...data.match.results,...data.links]) {
    out.push((link.edited?'Codex 整理 · ':'模型候选 · ')+'**'+link.type+'** ['+link.a+'] 与 ['+link.b+'] '+link.text)
    if(link.left && link.right)out.push('- ['+link.a+'] '+link.left+'\n- ['+link.b+'] '+link.right)
  }
  for(const d of data.docs) {
    out.push('## ['+d.n+'] '+d.title, [d.card?.authors.join('、'),d.card?.kind,d.kind,d.url].filter(Boolean).join(' · '))
    if(d.aliases.length) out.push('归并来源 '+d.aliases.join('、'))
    for(const i of d.card?.items || []) {
      out.push((i.edited?'补注 · ':'')+'**['+i.id+'] '+i.type+'** '+i.text)
      for(const p of i.refs) out.push('> '+(p.page?'第 '+p.page+' 页 · ':'')+'字符 ['+p.start+', '+p.end+')　'+p.text.replaceAll('\n','\n> '))
    }
  }
  return out.join('\n\n')
}

export function Studies({id}:{id:string}) {
  const [filter,select]=useState('全部')
  const [query,search]=useState('')
  const endpoint='/api/v2/studies/'+id
  const view=useQuery({
    queryKey:['studies',id],
    queryFn:async()=>{
      const res=await fetch(endpoint)
      if(!res.ok) throw Error()
      return res.json() as Promise<Result>
    },
    refetchInterval:q=>[q.state.data?.status.state,q.state.data?.match.state].some(v=>v==='queued'||v==='running')?3000:false,
  })
  const start=useMutation({
    mutationFn:async()=>{
      const res=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
      if(!res.ok)throw Error()
    },onSuccess:()=>view.refetch()
  })
  const compare=useMutation({
    mutationFn:async()=>{
      const res=await fetch(endpoint+'/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
      if(!res.ok)throw Error()
    },onSuccess:()=>view.refetch()
  })
  const data=view.data
  if(view.isError)return <p>无法读取证据库。</p>
  if(!data)return <p>正在读取文献…</p>
  const map=new Map(data.docs.flatMap(d=>d.card?.items.map(item=>[item.id,{study:d,item}] as const) || []))
  const filters=['全部',...new Set([...map.values()].map(v=>v.item.type))]
  const existing=data.links.filter(l=>l.edited)
  const automatic=[...data.match.results,...data.links.filter(l=>!l.edited)]
  const rejected=Object.entries(data.match.diagnostics)
  const renderLink=(link:Link)=><details className="pair" key={link.a+'-'+link.b}>
    <summary><strong>{link.type}</strong>　{link.text}</summary>
    <div className="sides">
      {[link.a,link.b].map((k,i)=>{
        const pair=map.get(k)
        if(!pair)return null
        return <div key={k}>
          <small>[{pair.study.n}] {pair.study.title}</small>
          {(i?link.right:link.left) && <p>{i?link.right:link.left}</p>}
          <Finding {...pair}/>
        </div>
      })}
    </div>
  </details>
  const s=data.status
  const visible=data.docs.map(study=>{
    const match=[study.title,study.card?.kind,...(study.card?.authors || [])].join(' ').toLowerCase().includes(query.trim().toLowerCase())
    const items=(study.card?.items || []).filter(i=>(filter==='全部'||filter===i.type)&&(match||i.text.toLowerCase().includes(query.trim().toLowerCase())))
    return {study,items,show:items.length || (match && filter==='全部')}
  }).filter(d=>d.show)
  return <div className="studies">
    <div className="row"><a className="back" href={'#report-'+id}>返回报告</a>
      {map.size>0 && <button className="push" onClick={()=>download('md',asMarkdown(data))}>导出文献笔记</button>}
    </div>
    <h1>文献证据库</h1>
    {!data.docs.length?<p>这份报告没有可研读的公开正文或 PDF 节选。</p>:<>
      <p>已整理 {data.docs.filter(d=>d.card).length} / {data.docs.length} 组文献　·　{map.size} 条陈述　·　{automatic.length} 组自动对照　·　{existing.length} 组补注</p>
      <p className="muted">按正文或长标题归并相同来源，沿用报告编号。点击陈述查看原文。模型根据节选判断文献类型，同一结论的多次转述不能视为独立验证。补注由 Codex 对照原文整理。</p>
      {s.state==='idle' && <div className="panel">
        <b>逐篇研读已引用的公开材料</b>
        <p>仅把已归档的公开片段交给配置的模型，复用已有笔记。本轮最多新读 12 组，最多调用 {s.maximum} 次模型，不改写报告。</p>
        <button className="primary" disabled={start.isPending} onClick={()=>start.mutate()}>整理证据并对照</button>
        {start.isError && <p role="alert">提交失败，请检查模型配置。</p>}
      </div>}
      {s.detail && <small role="status">{s.detail} · 本次模型请求 {s.used}/{s.maximum}</small>}
      {data.series.map(row=><SeriesPanel row={row} key={row.a.span.pid+row.b.span.pid+row.metric+row.unit}/>)}
      {data.match.available && <section className="panel">
        <h2>跨文献自动对照</h2>
        <p className="muted">模型候选，仅核对条目编号和数字。展开比较两侧的方法与结论，再点击陈述回查证据。</p>
        {data.match.state==='idle' && !automatic.length && ['done','partial'].includes(s.state) &&
          <button className="primary" disabled={compare.isPending} onClick={()=>compare.mutate()}>用原文重新对照 · 1 次模型请求</button>}
        {compare.isError && <p>请求未成功，请检查本地服务。</p>}
        {['queued','running'].includes(data.match.state) && <p>正在对照原文，离开页面仍会继续。</p>}
        {data.match.state==='failed' && <p>对照中断，没有自动重发请求。</p>}
        {data.match.state==='empty' && <p>本次没有可用的文献对照。</p>}
        {automatic.map(renderLink)}
        {rejected.map(([why,n])=><small className="muted" key={why}>{why} · {n}</small>)}
      </section>}
      {existing.length>0 && <section className="panel">
        <h2>Codex 整理的对照</h2>
        {existing.map(renderLink)}
      </section>}
      <h2>逐篇查阅</h2>
      <input className="topic" aria-label="查找文献" placeholder="作者、篇名或结论关键词" value={query} onChange={e=>search(e.target.value)}/>
      <div className="row">{filters.map(t=><button key={t} className={filter===t?'primary':''} aria-pressed={filter===t} onClick={()=>select(t)}>{t}</button>)}</div>
      {!visible.length && <p>没有符合条件的材料。</p>}
      {visible.map(({study:d,items})=><article className="panel" key={d.n}>
        <small>{d.card?.kind || '未整理'} · {d.kind}{d.aliases.length?' · 合并来源 '+d.aliases.join('、'):''}</small>
        <h3><a href={d.url} target="_blank" rel="noreferrer">[{d.n}] {d.title}</a></h3>
        {d.card?.authors.length ? <p>{d.card.authors.join('、')}</p> : null}
        {items.map(i=><Finding key={i.id} item={i} study={d}/>)}
      </article>)}
    </>}
  </div>
}
