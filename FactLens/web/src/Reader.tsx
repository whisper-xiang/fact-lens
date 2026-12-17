import { Audit, archive } from './Audit'
import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { download, heading, markdown, references, sections, tables, warnings } from './export'
import { report, rereview, type Source, type Evidence } from './api'

function useNarrow() {
  const [narrow, setNarrow] = useState(() => window.matchMedia('(max-width: 760px)').matches)
  useEffect(() => {
    const media = window.matchMedia('(max-width: 760px)')
    const onChange = () => setNarrow(media.matches)
    media.addEventListener('change', onChange)
    return () => media.removeEventListener('change', onChange)
  }, [])
  return narrow
}

export function ReportView({ id }: { id: string }) {
  const view = useQuery({ queryKey: ['report', id], queryFn: () => report(id) })
  const narrow = useNarrow()
  const opener = useRef<HTMLButtonElement | null>(null)
  const closeButton = useRef<HTMLButtonElement | null>(null)
  const [exportError, setError] = useState(false)
  const [reviewNote, setReviewNote] = useState<{ id?: string; text: string } | null>(null)
  async function reviewParagraph(index: number) {
    try {
      const job = await rereview(id, false, [index])
      setReviewNote(job.id ? { id: job.id, text: '已另存复审，这份报告的正文和引文没有改。' } : { text: '没有启动复审。' })
    } catch {
      setReviewNote({ text: '复审没有提交。' })
    }
  }
  async function rawExport() {
    try {
      download('json', JSON.stringify(await archive(id),null,2))
      setError(false)
    } catch { setError(true) }
  }
  const [picked, setPicked] = useState<Evidence | null>(null)
  const data = view.data
  const sources = new Map((data?.sources || []).map(item => [item.index, item]))
  useEffect(() => {
    if (!picked) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setPicked(null)
        opener.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    if (narrow) closeButton.current?.focus()
    else document.getElementById('source-' + picked.index)?.scrollIntoView({ block: 'nearest' })
    return () => window.removeEventListener('keydown', onKey)
  }, [picked, narrow])
  if (view.isError) return <p>没有读到这份报告。</p>
  if (!data) return <p className="muted">正在读取报告…</p>
  if (!data.ready) {
    return (
      <>
        <h1>{data.q || '报告'}</h1>
        <p>这份记录还没有可阅读的正文。</p>
        <p><a className="back" href={'#run-' + id}>返回进度</a></p>
      </>
    )
  }
  const active = picked ? sources.get(picked.index) : undefined
  const chapters = sections(data)
  const example = data.example
  const audit = data.prewrite
  const stats = data.libraryStats
  const appendix = data.appendices && Object.keys(data.appendices).length ? data.appendices : null
  const cite = (ref: Evidence, pos: number) => <button className="cite" key={pos} onClick={e => choose(ref,e.currentTarget)}>[{ref.index+1}]</button>
  function choose(ref: Evidence, button: HTMLButtonElement) {
    opener.current = button
    setPicked(ref)
  }
  function close() {
    setPicked(null)
    opener.current?.focus()
  }
  return (
    <div className="read">
      <nav className="toc" aria-label="目录">
        {chapters.map((chapter, index) => (
          <button key={chapter.title + index} type="button" onClick={() => document.getElementById('chapter-' + index)?.scrollIntoView({ block: 'start' })}>{heading(data,chapter.title)}</button>
        ))}
        {appendix && tables.map(([key,title]) => title && <button key={key} onClick={() => document.getElementById(key)?.scrollIntoView()}>{title}</button>)}
      </nav>
      <article className="prose">
        <div className="row"><a className="back" href={'#run-' + id}>返回进度</a>
          <a className="back" href={'#studies-'+id}>文献证据库</a>
          <button className="push" onClick={() => download('md',markdown(data))}>导出 Markdown</button>
          <button onClick={rawExport}>导出完整 JSON</button>
          {exportError && <small role="alert">未取得报告原始数据。</small>}
        </div>
        <h1>{data.reportTitle || data.q || '报告'}</h1>
        {data.cost ? <p className="muted">已记录模型请求 {data.cost.requests} 次 · 输入 {data.cost.input_tokens} · 输出 {data.cost.output_tokens}{data.cost.failed ? ' · 失败 ' + data.cost.failed : ''}</p> : null}
        {data.origin?.snapshot_id ? <p className="muted">起始快照 {data.origin.snapshot_id.slice(0, 8)} 已保留。{data.origin.search_id ? <a className="back" href={'#search-' + data.origin.search_id}>查看起始快照</a> : null} 搜索结果本身不会因这份报告改写。</p> : null}
        {data.origin?.supplements?.length ? <p className="muted">本次新增证据：{data.origin.supplements.map(item => item.reason).join('、')}。</p> : null}
        {data.updates?.length ? <div className="panel">
          <b>原文已更新</b>
          <p>旧报告仍显示当时的正文和引文。复审会另存为新版本。</p>
          {data.updates.map(item => <p key={item.paragraph}>第 {item.paragraph + 1} 段仍引用「{item.quote}」。{item.reason} <button type="button" onClick={() => reviewParagraph(item.paragraph)}>从这段复审</button></p>)}
          {reviewNote ? <p className="muted">{reviewNote.text}{reviewNote.id ? <a className="back" href={'#run-' + reviewNote.id}>查看复审进度</a> : null}</p> : null}
        </div> : null}
        {audit && <details>
          <summary>写前研读 · {audit.cards} / {audit.documents} 份正文形成卡片 · {audit.comparisons} 组对照 · {audit.facts} 条去重事实</summary>
          <p className="muted">以下为补检前的判断。展开对照可核对选材原文，最终结论以正文为准。</p>
          {audit.notes.map((line,i) => <p key={i}>{line}</p>)}
          {audit.chapters.map((chapter,i) => <div key={i}>
            <strong>{chapter.title} · 直接命中 {chapter.direct} 份正文</strong>
            {chapter.comparisons.map((item,j) => <details key={j}>
              <summary>{item.kind} · {item.reason}</summary>
              {item.ids.map(key => <blockquote key={key}>
                <small>[{key.split('.')[0]}] {audit.excerpts[key].title} · 字符位置 {key.split('.')[1]}</small>
                {audit.excerpts[key].quote}
              </blockquote>)}
            </details>)}
            {chapter.gaps.map(gap => <p className="muted" key={gap}>{gap}</p>)}
            {audit.searches.filter(s => s.chapter === i).map(s => <p key={s.query}>{s.engine}补检「{s.query}」 · {s.status}</p>)}
          </div>)}
        </details>}
        {data.edition ? <p className="muted">{data.edition}</p> : null}
        {warnings(data).map(line => <p className="muted" key={line}>{line}</p>)}
        {data.parent && <a className="back" href={'#report-'+data.parent}>查看上一版</a>}
        {data.planned?.some(t => !data.chapters?.some(c => c.title === t.title)) && <p><a className="back" href={'#run-'+id}>查看补写缺章方案</a></p>}
        {data.compare ? <Compare kept={data.compare.kept} added={data.compare.added} removed={data.compare.removed} citations={data.compare.citations} /> : null}
        {chapters.map((chapter, index) => (
          <section key={chapter.title + index} id={'chapter-' + index}>
            <h2>{heading(data,chapter.title)}</h2>
            {chapter.paragraphs.map((paragraph, nth) => (
              <p key={nth}>
                {paragraph.text}
                {paragraph.evidence.map(item => (
                  <button key={item.index} type="button" className={picked?.index === item.index ? 'cite current' : 'cite'} aria-label={'引用 ' + (item.index + 1) + ' ' + (sources.get(item.index)?.title || '')} onClick={event => choose(item, event.currentTarget)}>{item.index + 1}</button>
                ))}
              </p>
            ))}
            {example && chapter.title === data.chapters?.[0]?.title && <div className="panel">
              <h3>{example.title}</h3><small>{example.note}</small>
              <div className="scroll"><table><tbody>{[example.head,...example.lines].map((line,i) => <tr key={i}>{line.map((cell,k) => <td key={k}>{cell}</td>)}</tr>)}</tbody></table></div>
              <p>{example.body}</p>
            </div>}
          </section>
        ))}
        {appendix && tables.map(([key,title,head,empty]) => {
          const rows = appendix[key]?.filter(r => r.cells) || []
          return <section key={key} id={key}>
            {title && <h2>{title}</h2>}
            {rows.length ? <div className="scroll"><table>
              <thead><tr>{head.map(h => <th key={h}>{h}</th>)}</tr></thead>
              <tbody>{rows.map((row,i) => <tr key={i}>{row.cells.map((cell,j) => <td key={j}>{cell}{j === row.cells.length-1 && references(data,row.rows).map(cite)}</td>)}</tr>)}</tbody>
            </table></div> : <small>{empty}</small>}
          </section>
        })}
        {stats && <details><summary>本地资料库命中 {stats.matched} 份，引用 {stats.used} 份</summary>
          新增 {stats.added} 份，补全 {stats.upgraded} 份，与在线正文相同 {stats.shared} 份。引用数包含重复命中。
        </details>}
        {!!data.claims?.length && <details><summary>逐段主张与审稿结果</summary>{data.claims.map((claim,i) => <p key={i}>
          <small>{claim.type} · {claim.verdict || '无审稿记录'}</small> {claim.text}{claim.evidence.map(cite)}
        </p>)}</details>}
        {!appendix && data.gaps?.length ? <section><h2>仍待查明</h2><ul>{data.gaps.map(gap => <li key={gap}>{gap}</li>)}</ul></section> : null}
        {!!data.factSummary?.length && <details><summary>原子事实提取 · {data.factSummary.filter(t=>t.count>0).length}/{data.factSummary.length} 章有候选</summary>
          {data.factSummary.map((section,i) => <div key={i}>
            <b>{section.title}</b> · {section.count} 条
            {Object.entries(section.rejected).map(([reason,n]) => <small className="muted" key={reason}>{reason} · {n}</small>)}
          </div>)}
        </details>}
        {!!data.facts?.length && <details><summary>候选原子事实 · {data.facts.length} 条</summary>
          <small>用于研究选材，可能未通过最终审稿。</small>
          {data.facts.map((fact,i) => <details key={i}><summary>{fact.claim}</summary>
            {fact.sources?.map((src,k) => <blockquote key={k}><small className="muted">[{src.doc+1}] {src.title} · {src.kind} · 字符位置 {src.offset}</small>{src.quote}</blockquote>)}
          </details>)}
        </details>}
        {!!data.quality?.length && <details><summary>报告检查</summary>{data.quality.map(item => <div key={item.name}>{item.passed ? '通过' : '未通过'} · {item.name}</div>)}</details>}
        <Audit id={id} />
        {data.review?.issues?.length ? <p className="muted">{data.review.issues.join('　·　')}</p> : null}
      </article>
      <aside className="rail" aria-label="参考文献">
        <b>参考文献</b>
        {(data.sources || []).map(source => <SourceCard key={source.index} source={source} picked={picked?.index === source.index ? picked : null} />)}
      </aside>
      {narrow && picked && active ? (
        <div className="drawer" role="dialog" aria-modal="true" aria-label="引用">
          <div className="row"><b>引用 {picked.index + 1}</b><button ref={closeButton} type="button" className="push" onClick={close}>关闭</button></div>
          <SourceCard source={active} picked={picked} />
        </div>
      ) : null}
    </div>
  )
}

function Compare({ kept, added, removed, citations }: { kept: number; added: string[]; removed: string[]; citations: { added: string[]; removed: string[] } }) {
  return (
    <div className="panel">
      <b>与上一版对照</b>
      <p>措辞相同的段落 {kept} 段。新增 {added.length} 段，删去 {removed.length} 段。引用新增 {citations.added.length}，移除 {citations.removed.length}。</p>
    </div>
  )
}

function Context({ item }: { item: Evidence }) {
  const [open, setOpen] = useState(false)
  const view = useQuery({
    queryKey: ['context',item.passageId], enabled: open && !!item.passageId,
    queryFn: async () => {
      const response = await fetch('/api/v2/passages/' + item.passageId)
      if (!response.ok) throw Error()
      return response.json() as Promise<{ text: string; before: string; after: string; start: number; mismatch?: boolean }>
    }
  })
  const p = view.data
  const offset = (item.start ?? 0) - (p?.start ?? 0)
  const end = offset + item.quote.length
  return <>
    <blockquote>{item.quote}</blockquote>
    {item.passageId && <details onToggle={e => setOpen(e.currentTarget.open)}>
      <summary>{item.page ? '第 '+item.page+' 页 · ' : ''}查看上下文</summary>
      {view.isError || p?.mismatch ? '无法核对原文位置' : !p ? '读取中…' : p.text.slice(offset,end) !== item.quote ? '引文与原文不符' :
        <div>{p.before}{p.text.slice(0,offset)}<mark>{item.quote}</mark>{p.text.slice(end)}{p.after}</div>}
    </details>}
  </>
}

function SourceCard({ source, picked }: { source: Source; picked: Evidence | null }) {
  const quotes = picked ? [picked,...(picked.more || [])] : [{index:source.index,quote:source.quote}]
  return (
    <article id={'source-' + source.index} className={picked ? 'current' : ''}>
      <small>{source.kind || '资料'}{source.libraryVersion ? ' · 本地留存' : ''} · {source.index + 1}</small>
      {source.url ? <a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a> : <span>{source.title}</span>}
      {quotes[0]?.quote ? quotes.map((item,i) => <Context key={item.passageId || i} item={item} />) : <p className="muted">这段引用没有逐字定位。</p>}
    </article>
  )
}
