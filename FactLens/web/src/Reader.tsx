import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { report, type Source } from './api'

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
  const [picked, setPicked] = useState<{ index: number; quote: string } | null>(null)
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
  const quote = picked?.quote || active?.quote || ''
  function choose(index: number, quoteText: string, button: HTMLButtonElement) {
    opener.current = button
    setPicked({ index, quote: quoteText })
  }
  function close() {
    setPicked(null)
    opener.current?.focus()
  }
  return (
    <div className="read">
      <nav className="toc" aria-label="目录">
        {(data.chapters || []).map((chapter, index) => (
          <button key={chapter.title + index} type="button" onClick={() => document.getElementById('chapter-' + index)?.scrollIntoView({ block: 'start' })}>{chapter.title}</button>
        ))}
      </nav>
      <article className="prose">
        <p><a className="back" href={'#run-' + id}>返回进度</a></p>
        <h1>{data.q || '报告'}</h1>
        {data.edition ? <p className="muted">{data.edition}</p> : null}
        {data.compare ? <Compare kept={data.compare.kept} added={data.compare.added} removed={data.compare.removed} citations={data.compare.citations} /> : null}
        {(data.chapters || []).map((chapter, index) => (
          <section key={chapter.title + index} id={'chapter-' + index}>
            <h2>{chapter.title}</h2>
            {chapter.paragraphs.map((paragraph, nth) => (
              <p key={nth}>
                {paragraph.text}
                {paragraph.evidence.map(item => (
                  <button key={item.index} type="button" className={picked?.index === item.index ? 'cite current' : 'cite'} aria-label={'引用 ' + (item.index + 1) + ' ' + (sources.get(item.index)?.title || '')} onClick={event => choose(item.index, item.quote, event.currentTarget)}>{item.index + 1}</button>
                ))}
              </p>
            ))}
          </section>
        ))}
        {data.gaps?.length ? <section><h2>仍待查明</h2><ul>{data.gaps.map(gap => <li key={gap}>{gap}</li>)}</ul></section> : null}
        {data.review?.issues?.length ? <p className="muted">{data.review.issues.join('　·　')}</p> : null}
      </article>
      <aside className="rail" aria-label="参考文献">
        <b>参考文献</b>
        {(data.sources || []).map(source => <SourceCard key={source.index} source={source} quote={picked?.index === source.index ? quote : source.quote} current={picked?.index === source.index} />)}
      </aside>
      {narrow && picked && active ? (
        <div className="drawer" role="dialog" aria-modal="true" aria-label="引用">
          <div className="row"><b>引用 {picked.index + 1}</b><button ref={closeButton} type="button" className="push" onClick={close}>关闭</button></div>
          <SourceCard source={active} quote={quote} current />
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

function SourceCard({ source, quote, current }: { source: Source; quote: string; current: boolean }) {
  return (
    <article id={'source-' + source.index} className={current ? 'current' : ''}>
      <small>{source.kind || '资料'} · {source.index + 1}</small>
      {source.url ? <a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a> : <span>{source.title}</span>}
      {quote ? <blockquote>{quote}</blockquote> : <p className="muted">这段引用没有逐字定位。</p>}
    </article>
  )
}
