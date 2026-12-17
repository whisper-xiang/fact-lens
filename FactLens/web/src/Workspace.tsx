import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { download } from './export'

type Passage = { passageId: string; title: string; url: string; kind: string; text: string; before: string; after: string; page?: number; start: number; end: number }

function Title({ title, url }: { title: string; url: string }) {
  return /^https?:\/\//i.test(url) ? <a href={url} target="_blank" rel="noreferrer">{title}</a> : <b>{title}</b>
}

export function Library() {
  const [q, search] = useState('')
  const view = useQuery({
    queryKey: ['library', q], enabled: !!q,
    queryFn: async () => {
      const response = await fetch('/api/v2/library?q=' + encodeURIComponent(q))
      if (!response.ok) throw Error()
      return response.json() as Promise<Passage[]>
    }
  })
  return <>
    <h1>本地资料库</h1>
    <p>按关键词查找历次研究保存的原文与摘要。此处只检索本机。</p>
    <form className="row" onSubmit={e => { e.preventDefault(); search(String(new FormData(e.currentTarget).get('q')).trim()) }}>
      <input className="topic" name="q" maxLength={200} placeholder="如 统购统销" aria-label="资料关键词" required />
      <button className="primary">搜索资料</button>
    </form>
    <p role="status">{view.isError ? '读取失败' : view.isFetching ? '检索中…' : view.data ? view.data.length ? '显示最相关的 ' + view.data.length + ' 个片段' : '未命中，请尝试较短的关键词。' : ''}</p>
    {view.data?.map(p => <article className="panel" key={p.passageId}>
      <Title {...p} />
      <small className="muted">{p.kind} {p.page ? '· 第 ' + p.page + ' 页' : ''} · 字符区间 [{p.start}, {p.end})</small>
      <p>{p.text}</p>
      <details><summary>上下文</summary>{p.before}<mark>{p.text}</mark>{p.after}</details>
    </article>)}
  </>
}

type QuickResult = {
  q: string; notes: string[]; docs: { title: string; url: string; kind: string }[]
  chapters?: [string, [string, number[]][]][]
  rows: { type: string; text: string; e: [number, string][] }[]
}

function history(): QuickResult[] {
  try { const saved = JSON.parse(localStorage.fl || '[]'); return Array.isArray(saved) ? saved : [] } catch { return [] }
}

export function Quick() {
  const [items, setItems] = useState(history)
  const [result, show] = useState<QuickResult>()
  const [busy, wait] = useState(false)
  const [message, tell] = useState('')
  async function submit(form: HTMLFormElement) {
    const fields = new FormData(form)
    const paste = String(fields.get('paste')).trim()
    wait(true); tell('正在研读…'); show(undefined)
    try {
      const response = await fetch('/search', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ q: fields.get('q'), paste }) })
      if (!response.ok) throw Error()
      const value: QuickResult = await response.json()
      show(value); tell(value.docs.length ? '' : '没有找到可用资料。')
      if (!paste && value.chapters?.length) {
        const next = [value, ...history()].slice(0, 10)
        setItems(next)
        try { localStorage.fl = JSON.stringify(next) } catch { tell('浏览器存储不足，未保存。') }
      }
    } catch { tell('研读失败，请检查本地服务。') } finally { wait(false) }
  }
  return <>
    <h1>快速研究与材料导入</h1>
    <form onSubmit={e => {e.preventDefault(); void submit(e.currentTarget)}}>
      <input name="q" className="topic" placeholder="研究主题" maxLength={200} required />
      <textarea className="topic" rows={5} name="paste" placeholder="可选，粘贴材料，用单独一行 --- 分隔多份材料" maxLength={300000} />
      <p>留空时联网检索。粘贴内容会交给配置的模型研读，不保存到历史或资料库。</p>
      <button className="primary" disabled={busy}>开始研读</button>
    </form>
    <p role="status">{message}</p>
    <details><summary>本浏览器的快速研究（{items.length}）</summary>{items.map((v,i) => <button key={i} disabled={busy} onClick={() => { show(v); tell('') }}>{v.q}</button>)}</details>
    {result && <article className="prose">
      <h2>{result.q}</h2>
      <button onClick={() => download('json',JSON.stringify(result,null,2))}>导出 JSON</button>
      <small>{result.notes?.join(' · ')}</small>
      {result.chapters?.map(([title, ps],i) => <section key={i}><h2>{title}</h2>{ps.map(([body, refs],j) => <p key={j}>{body}<sup>{refs?.map(k => '['+(k+1)+']')}</sup></p>)}</section>)}
      {result.rows?.map((r,i) => <details key={i}><summary>{r.type} · {r.text}</summary>{r.e.map(([k,t],j) => <blockquote key={j}>[{k+1}] {t}</blockquote>)}</details>)}
      {result.docs.map((doc,i) => <p key={i}>[{i+1}] <Title {...doc} /> · {doc.kind}</p>)}
    </article>}
  </>
}
