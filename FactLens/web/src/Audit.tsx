import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

type Archive = {
  acquisition?: { title: string; route: string; url: string; status: string; chapters: number[]; index?: number; chars?: number }[]
  docs: { title: string; kind: string; url: string; source: string; access?: string; libraryVersion?: string }[]
  rows: { e: [number,string][] }[]
  review?: { decision: string; original?: string; reason?: string; removed?: string[] }[]
  notes?: string[]
  queries?: string[]
}

export async function archive(id: string): Promise<Archive> {
  const res = await fetch('/jobs/' + id)
  if (!res.ok) throw Error()
  const value = (await res.json()).result
  if (!value) throw Error()
  return value
}

export function Audit({id}: {id: string}) {
  const [open,setOpen] = useState(false)
  const [filter,setFilter] = useState('全部')
  const view = useQuery({queryKey:['archive',id], queryFn: () => archive(id), enabled:open, staleTime:Infinity})
  const data = view.data
  const cited = new Set(data?.rows?.flatMap(r => r.e?.map(pair => pair[0]) || []))
  return <details onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>阅读范围与审稿记录</summary>
    {view.isError ? '读取失败' : !data ? '正在读取资料…' : <>
      {!!data.acquisition?.length && <details>
        <summary>追查原文 · 读到 {data.acquisition.filter(r => r.index !== undefined).length} 项，正文引用 {data.acquisition.filter(r => r.index !== undefined && cited.has(r.index)).length} 项</summary>
        <p className="muted">按来源和检索路径列出。读到节选不代表已核对全文。统计表按行保留表头和基期。</p>
        {data.acquisition.map((r,i) => <div key={i}>
          <b>{r.route}</b> · {r.index !== undefined && '[' + (r.index+1) + '] '}
          {/^https?:[/][/]/i.test(r.url) ? <a target="_blank" rel="noreferrer" href={r.url}>{r.title}</a> : r.title}
          <p className="muted">{r.status} {r.index !== undefined && (cited.has(r.index) ? ' · 正文已引用' : ' · 正文未引用')} · 检索目标为第 {r.chapters.map(n => n+1).join('、')} 章</p>
        </div>)}
      </details>}
      <div className="row">
        {['全部','已读正文','仅摘要或标题','已引用','本地留存'].map(label =>
          <button key={label} aria-pressed={filter === label} className={filter === label ? 'primary' : ''} onClick={() => setFilter(label)}>{label}</button>)}
      </div>
      <div className="audit">
        {data.docs.map((d,i) => {
          const body = ['正文','网页正文节选','PDF 文本节选'].includes(d.kind)
          if ((filter === '已读正文' && !body) || (filter === '仅摘要或标题' && body) ||
              (filter === '已引用' && !cited.has(i)) || (filter === '本地留存' && !d.libraryVersion)) return null
          return <div key={i}>[{i+1}] {/^(https?):\/\//i.test(d.url) ? <a target="_blank" rel="noreferrer" href={d.url}>{d.title}</a> : d.title}
            <small className="muted">{d.source} · {d.kind} · {d.access}</small></div>
        })}
      </div>
      <details><summary>检索式与渠道记录</summary><div className="audit">
        {[...(data.queries || []),...(data.notes || [])].map((text,i) => <div key={i}>{text}</div>)}
      </div></details>
      <details><summary>段落处理记录（{data.review?.length || 0}）</summary>
        <div className="audit">{data.review?.map((item,i) => <div key={i}>
          <b>{item.decision}</b> · {item.reason}
          {typeof item.original === 'string' && <div>{item.original}</div>}
          {item.removed?.map((line,k) => <del key={k}>{line}</del>)}
        </div>)}</div>
      </details>
    </>}
  </details>
}
