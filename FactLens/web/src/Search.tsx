import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { factEvidence, researchFromSnapshot, searchJob, snapshotFacts, startSearch, type SearchFact } from './api'
import { ModeLinks } from './Outline'

const FILTERS = ['全部', '事实', '数据', '观点', '待核线索', '来源'] as const

export function SearchHome({ initial = '', fromSearch = false }: { initial?: string; fromSearch?: boolean }) {
  const [topic, setTopic] = useState(initial)
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    const q = topic.trim()
    if (!q || busy) return
    setBusy(true)
    setNotice('正在提交搜索，不会开始写作。')
    try {
      const job = await startSearch(q, '')
      if (!job.id) throw new Error('missing')
      location.hash = '#search-' + job.id
    } catch {
      setNotice('搜索没有提交。')
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <ModeLinks mode="search" topic={topic} />
      <h1>先看有据可查的事实</h1>
      <p className="muted">搜索只返回可定位的事实、线索和来源。它不会生成报告。</p>
      <form onSubmit={event => { void submit(event) }}>
        <input className="topic" aria-label="搜索主题" maxLength={200} placeholder="输入事件或问题" value={topic} onChange={event => setTopic(event.target.value)} required />
        <div className="row">
          <button className="primary" type="submit" disabled={busy || !topic.trim()}>搜索事实</button>
          {fromSearch ? <small className="muted">选中结果后可以再深入研究。</small> : null}
        </div>
        <p role="status">{notice}</p>
      </form>
    </>
  )
}

export function SearchResult({ id, fromSearch, onResearch }: { id: string; fromSearch: boolean; onResearch: (id: string) => void }) {
  const job = useQuery({ queryKey: ['search', id], queryFn: () => searchJob(id), refetchInterval: query => query.state.data?.state === 'running' ? 1500 : false })
  const snapshot = job.data?.snapshot_id || ''
  const facts = useQuery({ queryKey: ['snapshot', snapshot], queryFn: () => snapshotFacts(snapshot), enabled: !!snapshot })
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('全部')
  const [picked, setPicked] = useState<string[]>([])
  const [edge, setEdge] = useState<string[]>([])
  const [active, setActive] = useState('')
  const [question, setQuestion] = useState('')
  const [note, setNote] = useState('')
  const evidence = useQuery({ queryKey: ['evidence', active], queryFn: () => factEvidence(active), enabled: !!active })
  if (job.isError) return <p>没有读到这次搜索。</p>
  if (!job.data) return <p className="muted">正在读取搜索…</p>
  const data = facts.data
  const visible = (data?.facts || []).filter(fact => filter === '全部' || filter === '来源' || fact.kind === filter)
  const clues = filter === '全部' || filter === '待核线索' ? data?.clues || [] : []
  function toggle(fact: SearchFact) {
    setPicked(list => list.includes(fact.id) ? list.filter(item => item !== fact.id) : [...list, fact.id])
    setActive(fact.id)
  }
  function toggleEdge(edgeId: string, ids: string[]) {
    const on = ids.every(item => picked.includes(item)) && edge.includes(edgeId)
    setEdge(list => on ? list.filter(item => item !== edgeId) : [...list, edgeId])
    setPicked(list => on ? list.filter(item => !ids.includes(item)) : [...new Set([...list, ...ids])])
    setActive(ids[0] || '')
  }
  async function research() {
    if (!snapshot || !picked.length) return
    setNote('正在提交已选材料…')
    try {
      const created = await researchFromSnapshot(snapshot, picked, edge, question || job.data?.q || '')
      if (created.state === 'budget') { setNote('预算不足。可以取消部分选择，或提高请求上限。'); return }
      if (created.state === 'invalid' || created.state === 'conflict') { setNote('选择与快照不一致，没有提交。'); return }
      if (created.id) onResearch(created.id)
    } catch {
      setNote('深入研究没有提交。')
    }
  }
  const selectedFacts = (data?.facts || []).filter(fact => picked.includes(fact.id))
  return (
    <div className="search-layout">
      <div>
        <ModeLinks mode="search" topic={job.data.q || ''} />
        <div className="row"><a className="back" href="#search">新的搜索</a><small className="push">{job.data.stage || job.data.state}</small></div>
        <h1>{job.data.q}</h1>
        <p className="muted">{data?.as_of ? '截至 ' + data.as_of + '。' : ''}{data?.partial ? '这是首批可核验结果，其余仍在补齐。' : '境外参照默认是中国大陆。'}未知归属不计入境外。</p>
        <p className="muted">渠道请求 {job.data.channels?.requests || 0} · 已记录模型请求 {job.data.cost?.requests || 0} 次 · 输入 {job.data.cost?.input_tokens || 0} · 输出 {job.data.cost?.output_tokens || 0}</p>
        <div className="row" role="tablist" aria-label="结果筛选">
          {FILTERS.map(item => <button type="button" key={item} role="tab" aria-selected={filter === item} className={filter === item ? 'primary' : ''} onClick={() => setFilter(item)}>{item}</button>)}
        </div>
        {data?.stats ? <p className="muted">境外发布机构 {data.stats.foreign || 0} · 事发地媒体 {data.stats.local || 0} · 语言 {Object.entries(data.stats.languages || {}).map(([name, count]) => name + ' ' + count).join('、') || '未标注'} · 独立来源链 {data.stats.independent || 0} · 正文可读 {data.stats.readable || 0}</p> : null}
        {(data?.failures || []).map(line => <p key={line} role="status">{line}</p>)}
        {(data?.gaps || []).map(line => <p className="muted" key={line}>{line}</p>)}
        {!data && job.data.state === 'running' ? <p className="muted">正在检索，已完成的线索会先出现。</p> : null}
        {data && !visible.length && !clues.length ? <p>这一筛选项下还没有可展示的结果。</p> : null}
        <div className="results">
          {visible.map(fact => (
            <article key={fact.id} className={active === fact.id ? 'current' : ''}>
              <label><input type="checkbox" checked={picked.includes(fact.id)} onChange={() => toggle(fact)} /> {fact.text}</label>
              <small>{fact.kind} · {fact.status} · 证据 {fact.evidence}</small>
              <button type="button" onClick={() => setActive(fact.id)}>查看证据</button>
            </article>
          ))}
          {clues.map(clue => <article key={clue.reason + clue.title}><b>线索</b> {clue.title || clue.channel}<small>{clue.reason}</small></article>)}
        </div>
        {(data?.edges || []).filter(item => item.kind === '冲突' || item.kind === '口径差异').map(item => {
          const ids = [item.from_fact, item.to_fact].filter((value): value is string => !!value)
          return (
            <div className="panel" key={item.edge_id}>
              <label><input type="checkbox" checked={ids.every(value => picked.includes(value)) && edge.includes(item.edge_id)} onChange={() => toggleEdge(item.edge_id, ids)} /> {item.kind}</label>
              <p className="muted">勾选后带入双方证据。取消后研究范围回到勾选前的结果。</p>
            </div>
          )
        })}
        {fromSearch ? (
          <div className="panel">
            <b>深入研究已选材料</b>
            <p>{picked.length ? '已选 ' + picked.length + ' 条。取消勾选会恢复原来的搜索结果。' : '还没有选择。空的事实库也可以从深度研究直接开始。'}</p>
            {selectedFacts.map(fact => <p key={fact.id}>{fact.text}</p>)}
            <input className="topic" aria-label="研究问题" placeholder="想回答的问题" value={question} onChange={event => setQuestion(event.target.value)} />
            <button className="primary" type="button" disabled={!picked.length} onClick={() => { void research() }}>深入研究</button>
            {note ? <p role="status">{note}</p> : null}
          </div>
        ) : null}
      </div>
      <Evidence items={evidence.data?.items || []} narrow={false} />
    </div>
  )
}

function Evidence({ items, narrow }: { items: { quote: string; url: string; time: string; role: string; speaker?: string; language?: string; translation?: string }[]; narrow: boolean }) {
  const body = items.length ? items.map((item, index) => (
    <article key={item.quote + index}>
      <small>{[item.role, item.speaker, item.language, item.time].filter(Boolean).join(' · ')}</small>
      <blockquote>{item.quote}</blockquote>
      {item.translation ? <p>{item.translation}</p> : null}
      {item.url ? <a href={item.url}>原始链接</a> : null}
    </article>
  )) : <p className="muted">点开一条事实，这里显示原文位置。</p>
  return <aside className={narrow ? 'drawer' : 'evidence-rail'} aria-label="证据">{body}</aside>
}
