import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { factEvidence, researchFromSnapshot, searchJob, snapshotFacts, startSearch, type SearchFact, type FactEvidence } from './api'
import { FactOverview } from './FactOverview'
import { ModeLinks } from './Outline'

const FILTERS = ['全部', '全文新增', '事实', '数据', '观点', '修正', '撤回', '待核线索', '来源'] as const

export function SearchHome({ initial = '', fromSearch = false }: { initial?: string; fromSearch?: boolean }) {
  const [topic, setTopic] = useState(initial)
  const [notice, setNotice] = useState('')
  const [days,setDays] = useState(14)
  const [languages,setLanguages] = useState('zh,en')
  const [supplement,setSupplement] = useState(true)
  const [budget,setBudget] = useState(9)
  const history = useQuery({queryKey:['search-history'],queryFn:async () => {
    const res = await fetch('/api/v2/searches')
    if (!res.ok) return []
    return await res.json() as {id:string;q:string;created:string;stage:string}[]
  }})
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    const q = topic.trim()
    if (!q || busy) return
    setBusy(true)
    setNotice('正在提交搜索，不会开始写作。')
    try {
      const job = await startSearch(q, days, languages.split(','), budget, supplement)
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
      <p className="muted">搜索会列出候选主张、原文证据和待核线索。</p>
      <form onSubmit={event => { void submit(event) }}>
        <input className="topic" aria-label="搜索主题" maxLength={200} placeholder="输入事件或问题" value={topic} onChange={event => setTopic(event.target.value)} required />
        <div className="row">
          <label>时间 <select value={days} onChange={e => setDays(Number(e.target.value))}>
            {[1,7,14,30,0].map(d => <option key={d} value={d}>{d ? '最近 '+d+' 天' : '不限时间'}</option>)}
          </select></label>
          <label>检索语言 <select value={languages} onChange={e => setLanguages(e.target.value)}>
            <option value="zh,en">中文与英文</option><option value="zh,en,ja">中英日</option><option value="zh,en,fr">中英法</option><option value="zh,en,es">中英西</option><option value="zh">中文</option>
          </select></label>
          <label>模型预算 <select value={budget} onChange={e=>setBudget(Number(e.target.value))}>
            {[12,9,6,0].map(n=><option key={n} value={n}>{n ? '最多 '+n+' 次' : '仅检索线索'}</option>)}
          </select></label>
          <label><input type="checkbox" checked={supplement && budget>0} disabled={!budget} onChange={e=>setSupplement(e.target.checked)} /> 按证据缺口补检一轮</label>
          <button className="primary" type="submit"  disabled={busy || !topic.trim()}>搜索事实</button>
          {fromSearch ? <small className="muted">选中结果后可以再深入研究。</small> : null}
        </div>
        <small className="muted">时间按报道发布时间筛选。联网规划、正文提取、拆分和语义归并共享预算，可能产生费用。补检共享预算，首轮结束需剩余至少 3 次请求。仅检索线索不调用模型。</small>
        <p role="status">{notice}</p>
      </form>
      {history.data?.length ? <section><h2>最近搜索</h2>{history.data.slice(0,10).map(j =>
        <p key={j.id}><a href={'#search-'+j.id}>{j.q}</a> <small>{j.created.slice(0,16).replace('T',' ')} · {j.stage}</small></p>)}</section> : null}
    </>
  )
}

export function SearchResult({ id, fromSearch, onResearch }: { id: string; fromSearch: boolean; onResearch: (id: string) => void }) {
  const job = useQuery({ queryKey: ['search', id], queryFn: () => searchJob(id), refetchInterval: query => query.state.data?.state === 'running' ? 1500 : false })
  const snapshot = job.data?.snapshot_id || ''
  const facts = useQuery({ queryKey: ['snapshot', snapshot], queryFn: () => snapshotFacts(snapshot), enabled: !!snapshot })
  const [rereading,setRereading]=useState(false)
  const [readError,setReadError]=useState('')
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('全部')
  const [picked, setPicked] = useState<string[]>([])
  const [edge, setEdge] = useState<string[]>([])
  const [original,setOriginal]=useState(false)
  const [active, setActive] = useState('')
  const [question, setQuestion] = useState('')
  const [note, setNote] = useState('')
  const evidence = useQuery({ queryKey: ['evidence', snapshot, active], queryFn: () => factEvidence(active,snapshot), enabled: !!active })
  if (job.isError) return <p>没有读到这次搜索。</p>
  if (!job.data) return <p className="muted">正在读取搜索…</p>
  const data = facts.data
  const overview=data?.overview
  const byId=new Map(data?.facts.map(f=>[f.id,f]))
  const ordered=!original && overview ? overview.order.flatMap(id=>byId.get(id) || []) : data?.facts || []
  function openEvidence(id:string) {
    setActive(id)
    if (matchMedia('(max-width: 760px)').matches) {
      document.querySelector('.evidence-rail')?.scrollIntoView({block:'start'})
    }
  }
  const visible = ordered.filter(fact => filter === '全部' || fact.kind === filter || (filter === '全文新增' && fact.change === '全文新增候选'))
  const clues = filter === '全部' || filter === '待核线索' ? data?.clues || [] : []
  async function reread(trace=false) {
    if (rereading || !snapshot) return
    setReadError('')
    setRereading(true)
    try {
      const res=await fetch('/api/v2/searches',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},
        body:JSON.stringify({q:job.data?.q,[trace?'origin_snapshot':'reread_snapshot']:snapshot,max_model_requests:trace?7:10})})
      if (!res.ok) throw new Error()
      location.hash='#search-'+(await res.json()).id
    } catch { setReadError(trace?'未能提交原始信源追踪。':'未能提交全文复核。') }
    finally {setRereading(false)}
  }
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
  const audit = data?.followup
  const acquisition=data?.origins?.acquisition
  const coverage=data?.origins?.coverage
  const rate=(m:{covered:number;total:number})=>m.total ? m.covered+' / '+m.total+'（'+(100*m.covered/m.total).toFixed(1)+'%）' : '暂无可评估主张'
  const matches=data?.origins?.matches || []
  const pages=[...new Map(matches.map(m=>[m.version,m])).values()]
  const selectedFacts = (data?.facts || []).filter(fact => picked.includes(fact.id))
  return (
    <div className="search-layout">
      <div>
        <ModeLinks mode="search" topic={job.data.q || ''} />
        <div className="row"><a className="back" href="#search">新的搜索</a><small className="push">{job.data.stage || job.data.state}</small></div>
        <h1>{job.data.q}</h1>
        <p className="muted">{data?.as_of ? '截至 ' + data.as_of + '。' : ''}{data?.partial ? '这是首批可核验结果，其余仍在补齐。' : '境外参照默认是中国大陆。'}未知归属不计入境外。</p>
        {overview && <div className="row brief-nav"><a href="#all-facts" onClick={e=>{e.preventDefault();document.getElementById('all-facts')?.scrollIntoView()}}>查看全部 {data?.facts.length} 条 ↓</a><span>点选主张核对原文 · 排名不代表可信度</span></div>}
        {overview && !original && <FactOverview overview={overview} facts={data?.facts || []} active={active} open={openEvidence} />}
        {!!data?.queries?.length && !data.partial && job.data.state==='done' && <details className="search-audit origins" open={!!data.origins}>
          <summary>追踪原始信源{acquisition ? ' · 新获取 '+(coverage?.added.length ?? acquisition.retrieved.length)+' 份 · 存档补识别 '+(acquisition.reclassified?.length || 0)+' 份' : data.origins && ' · '+pages.length+' 份候选原文'}</summary>
          {data.origins && <>
            <p>{audit?.state} · {data.origins.state}。新增正文 {audit?.read || 0} 份，模型新关联原始页 {pages.filter(m=>m.fresh).length} 份。发布身份和独立性待核。</p>
            {coverage && <section className="panel origin-coverage">
              <b>原件覆盖率 · {rate(coverage.before)} → {rate(coverage.after)}</b>
              <p>原件候选 {coverage.before.documents} → {coverage.after.documents} 份 · 新发布方 {coverage.new_publishers} 家 · 新增多方直接核验线索 {coverage.new_pairs} 对</p>
              {coverage.added.map(a=><p key={a.version}>{a.issuer} · {a.reason}</p>)}
              <small>按有原件引文关联的事实和数据主张计算。观点、未研读原稿不计入覆盖。多方核验线索仍需人工确认。</small>
              <details><summary>查看已覆盖与缺少原件的主张</summary>
                {data.facts.filter(f=>coverage.after.covered_ids.includes(f.id)||coverage.after.missing.includes(f.id)).map(f=><p key={f.id}>
                  <button onClick={()=>openEvidence(f.id)}>{coverage.after.covered_ids.includes(f.id)?'已覆盖':'缺原件'}</button> {f.text}
                </p>)}
              </details>
              <p>尝试链接 · {coverage.hops.map((n,i)=>'第 '+(i+1)+' 跳 '+n+' 个').join(' · ')}</p>
            </section>}
            {acquisition && <>
              {(!!acquisition.actors?.length || !!acquisition.actor_attempts?.length) && <details><summary>参与方补搜 · {acquisition.actors?.length ?? 0} 次查询，读取 {acquisition.actor_attempts?.length ?? 0} 次</summary>
                {acquisition.actors?.map((a,i)=><section key={i}>
                  <p>{a.url ? <a href={a.url} target="_blank" rel="noreferrer">{a.name}</a> : a.name} · {a.role} · {a.engine} · {a.state} · {a.raw != null ? '返回 '+a.raw+' 条，新增 ' : ''}{a.hits} 条</p>
                  {a.fallback && <small>切换原因　{a.fallback}</small>}
                  <p>{a.context}</p><p>检索词　{a.query}</p>
                </section>)}
                {acquisition.actor_attempts?.map((d,i)=><section key={i}>
                  <p>{d.engine && d.engine+' · '}{d.kind} · {d.actor} · {d.status} · <a href={d.detail?.resolved || d.url} target="_blank" rel="noreferrer">{d.label || d.url}</a></p>
                  {d.detail?.method && <small>{[d.detail.method,(d.detail.characters ?? 0)+' 字符',d.detail.byline,d.detail.date_basis,d.detail.stamp].filter(Boolean).join(' · ')}</small>}
                  {d.parent && d.parent!==d.url && <p><a href={d.parent} target="_blank" rel="noreferrer">查看提供此链接的页面</a></p>}
                  {d.reference && <p><a href={d.reference.url} target="_blank" rel="noreferrer">同站页面于 {d.reference.date.slice(0,10)} 引用</a>，原件发布日期仍待核对。</p>}
                </section>)}
              </details>}
              {[...(acquisition.reclassified || []),...acquisition.retrieved].map(d=><article key={d.version} className="panel retrieved">
                <small>{d.kind} · {d.issuer} · {d.format} · {d.date.slice(0,10)}</small>
                <p><a href={d.url} target="_blank" rel="noreferrer">{d.title}</a></p>
                <p>{d.quote}</p>
                {d.basis && <small>{acquisition.reclassified?.includes(d) ? '存档补识别' : '新获取'} · {d.basis}</small>}
                {d.parent && <a href={d.parent} target="_blank" rel="noreferrer">查看引用此原件的页面 ↗</a>}
              </article>)}
              <details><summary>获取记录 · 检查 {acquisition.pages} 份存档网页，尝试 {acquisition.attempts.length} 个链接</summary>
                {acquisition.channels.map(c=><p key={c.channel}>{c.channel} · {c.status} · {c.count} 条</p>)}
                {acquisition.rooms.map(u=><p key={u}><a href={u} target="_blank" rel="noreferrer">发布中心 · {new URL(u).hostname}</a></p>)}
                {acquisition.attempts.map(d=><p key={d.url}>
                  {d.depth && '第 '+d.depth+' 跳 · '}{d.kind} · {d.status} · {d.path?.slice(0,-1).map((u,i)=><span key={i}><a href={u} target="_blank" rel="noreferrer">{new URL(u).hostname}</a> → </span>)}
                  <a href={d.path?.at(-1) || d.url} target="_blank" rel="noreferrer">{d.label}</a>
                </p>)}
              </details>
            </>}
            <p>本轮新增 {audit?.added || 0} 条候选主张，为 {audit?.reinforced || 0} 条已有主张补充证据。新增证据可来自二手报道。</p>
            {pages.map(m=><details key={m.version} className="panel">
              <summary>{m.fresh?'新发现':'已有存档'} · {m.issuer} · {m.kind}</summary>
              <p><a target="_blank" rel="noreferrer" href={m.url}>{m.title}</a></p>
              {matches.filter(x=>x.version===m.version).map(x=><article key={x.fact}>
                {x.target && <p>同一主张的报道 · <a href={x.target.url} target="_blank" rel="noreferrer">{x.target.quote}</a></p>}
                <p>{x.quote}</p>
                <button onClick={()=>openEvidence(x.fact)}>核对主张与证据</button>
              </article>)}
            </details>)}
            {!pages.length && <p>尚无经引文核对的原件与主张关联。候选页仅供复核。</p>}
          </>}
          {!!audit?.targets?.length && <details>
            <summary>查看追踪线索、检索词和网页读取结果</summary>
            {audit.targets.map(t=><p key={t.name}><button onClick={()=>openEvidence(t.fact)}>{t.name}</button> {t.quote}</p>)}
            {audit.queries?.map(q=><p key={q}>{q}</p>)}
            {audit.candidates?.map(c=><p key={c.url}>{c.status} · <a target="_blank" rel="noreferrer" href={c.url}>{c.title || c.url}</a></p>)}
          </details>}
          <p className="muted">按原时间范围检索参与方和海外报道，重读候选页，沿正文外链、发布中心和附件最多追踪三跳，将存档片段交给模型核对。最多 7 次模型请求，可能产生费用。结果另存为新快照。</p>
          <button disabled={rereading} onClick={()=>void reread(true)}>定向追踪原始信源</button>
          {readError && <p role="status">{readError}</p>}
        </details>}
        <details className="search-audit"><summary>检索过程、研读覆盖与费用</summary>
        <p className="muted">渠道请求 {job.data.channels?.requests || 0} · 已记录模型请求 {job.data.cost?.requests || 0} 次 · 输入 {job.data.cost?.input_tokens || 0} · 输出 {job.data.cost?.output_tokens || 0}</p>
        {data?.queries?.length && !data.partial && job.data.state==='done' ? <details>
          <summary>复核已有正文</summary>
          <p>将已保存的公开正文和原结果发送给模型，最多 10 次模型请求，可能产生费用。保留原快照，不重新联网搜索。</p>
          <button disabled={rereading} onClick={()=>void reread()}>开始全文复核</button>
          {readError && <p role="status">{readError}</p>}
        </details> : null}
        {data?.reading && <section className="panel">
          <b>全文研读 · {data.reading.complete} / {data.reading.documents} 份正文完整送读</b>
          <p>{data.reading.unread ? '仍有 '+data.reading.unread+' 个字符未覆盖，详见来源。' : '已覆盖全部存档正文。模型仍可能遗漏信息。'}</p>
          {data.recall && <p>复核前 {data.recall.before} 条 · 新增候选 {data.recall.added} 条 · 为 {data.recall.reinforced} 条补充证据</p>}
        </section>}
        {audit && !data?.recall && <section className="panel">
          <b>证据补检 · {audit.state}</b>
          <p>首轮 {audit.initial} 条 → 当前 {data?.facts.length} 条 · 新增候选 {audit.added ?? 0} 条 · 为 {audit.reinforced ?? 0} 条补充证据</p>
          {audit.hits != null && <p>返回 {audit.hits} 条引用 · 读到 {audit.read} 份新正文 · 复核 {audit.revisited ?? 0} 份存档 · 新增 {audit.evidence ?? 0} 条证据关联</p>}
          <p>仍待核查 · {audit.after.join('、') || '未检出缺口'}</p>
          <details><summary>查看首轮缺口与补检词</summary>
            <p>{audit.before.join('、') || '未检出缺口'}</p>
            {audit.queries?.map(q=><p key={q}>{q}</p>)}
          </details>
        </section>}
        {data?.stats ? <p className="muted">境外发布机构 {data.stats.foreign || 0} · 事发地媒体 {data.stats.local || 0} · 语言 {Object.entries(data.stats.languages || {}).map(([name, count]) => name + ' ' + count).join('、') || '未标注'} · 独立来源链 {data.stats.independent ?? '待核'} · 正文可读 {data.stats.readable || 0}</p> : null}
        {data?.stats?.split_state && <p className="muted">复合主张 · {data.stats.split_state} · 拆分 {data.stats.split_count} 条，增加 {data.stats.split_added} 条表述</p>}
        {data?.stats?.source_links != null && <p className="muted">溯源 · {data.stats.passages} 处原文 · {data.stats.evidence_links} 条证据关联 · {data.stats.source_links} 条来源关系 · {data.stats.direct_publishers} 家自述实测或核验</p>}
        {data?.stats?.merge_state && <p className="muted">语义归并 · {data.stats.merge_state} · {data.stats.before_merge} 条候选主张 → {data.facts.length} 条结果 · {data.stats.merged_groups} 组重复表述</p>}
        {!!data?.queries?.length && <details><summary>检索词</summary>{data.queries.map(q=><p key={q}>{q}</p>)}</details>}
        {(data?.failures || []).map(line => <p key={line} role="status">{line}</p>)}
        {(data?.gaps || []).map(line => <p className="muted" key={line}>{line}</p>)}
        </details>
        <div className="row" id="all-facts">
          <h2>全部结果 · {data?.facts.length ?? 0}</h2>
          {overview && <label className="push">排序 <select value={original?'original':'ranked'} onChange={e=>setOriginal(e.target.value==='original')}>
            <option value="ranked">重要性优先</option><option value="original">原始顺序</option>
          </select></label>}
        </div>
        <div className="row" role="tablist"  aria-label="结果筛选">
          {FILTERS.filter(item=>item!=='全文新增' || data?.recall).map(item => <button type="button" key={item} role="tab" aria-selected={filter === item} className={filter === item ? 'primary' : ''} onClick={() => setFilter(item)}>{item}</button>)}
        </div>
        {!data && job.data.state === 'running' ? <p className="muted">正在检索，已完成的线索会先出现。</p> : null}
        {filter === '来源' && data?.sources?.map((s,n) => <article key={s.id+n}>
          <p>{/^https?:[/][/]/.test(s.url) ? <a target="_blank" rel="noreferrer" href={s.url}>{s.title}</a> : s.title}</p>
          {s.unread && (s.unread.length ? <details><summary>未覆盖的字符区间</summary>{s.unread.map(([a,b])=><small key={a}>{a}–{b}（不含末位）</small>)}</details> : <small>已完整送读</small>)}
          <small>{[s.publisher,s.region,s.language,s.time].filter(Boolean).join(' · ')} · 支持 {s.count} 条</small>
        </article>)}
        {data && !(filter === '来源' && data.sources?.length) && !visible.length && !clues.length ? <p>这一筛选项下还没有可展示的结果。</p> : null}
        {!!visible.length && <p className="muted">以下是从报道中提取的候选主张。多篇报道可能同源，请查看原文核对发言人和限定条件。</p>}
        <div className="results">
          {visible.map(fact => (
            <article key={fact.id} className={active === fact.id ? 'current' : ''}>
              <label><input type="checkbox" checked={picked.includes(fact.id)} onChange={() => toggle(fact)} /> {(fact.members || 0) > 1 ? '代表表述 · ' : ''}{fact.text}</label>
              {fact.change && <strong>{fact.change} </strong>}
              <small>{fact.kind} · {fact.status} · 证据 {fact.evidence}</small>
              {fact.provenance && <small>涉及 {fact.provenance.documents} 篇 · {fact.provenance.chains} 组文档（按明确转载和相同正文去重） · {fact.provenance.judgment}</small>}
              {(fact.members || 0) > 1 && <small>合并了 {fact.members} 条表述，细节以各自原文为准</small>}
              {!original && overview && <small>排序依据 · {overview.info[fact.id].reasons.join('、')}</small>}
              <button type="button" onClick={() => openEvidence(fact.id)}>查看证据</button>
            </article>
          ))}
          {clues.map(clue => <article key={clue.reason + clue.title + clue.url}><b>线索</b> {clue.url && /^https?:[/][/]/.test(clue.url) ? <a target="_blank" rel="noreferrer" href={clue.url}>{clue.title}</a> : clue.title || clue.channel}<small>{clue.reason}</small></article>)}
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

function Evidence({ items, narrow }: { items: FactEvidence['items']; narrow: boolean }) {
  const body = items.length ? items.map((item, index) => (
    <article key={item.quote + index}>
      <small>{[item.role, item.speaker, item.language, item.time].filter(Boolean).join(' · ')}</small>
      {item.recalled && <b>全文复核 · </b>}
      {item.round === 2 && <b>{item.revisited ? '补检复核存档' : '补检新正文'}</b>}
      {item.trace && <div className="trace">
        <b>{item.trace.kind}</b> · {item.trace.publisher}
        {item.trace.byline && <p>页面署源 · {item.trace.byline}</p>}
        {item.trace.origin && item.trace.origin !== item.trace.byline && <p>所引来源 · {item.trace.origin}</p>}
        {item.trace.basis && <small>依据 · {item.trace.basis}</small>}
        {item.trace.links.map((link,i)=><details key={i}>
          <summary>{link.kind} · {link.peer}</summary>
          <p>{link.basis}</p>
          {/^https?:[/][/]/.test(link.url) && <a href={link.url} target="_blank" rel="noreferrer">对照报道</a>}
        </details>)}
      </div>}
      {item.parent && <details><summary>处理前的主张</summary><p>{item.parent}</p></details>}
      {item.context && <details open>
        <summary>同文上下文 · 字符 {item.context.start}–{item.context.end}</summary>
        <blockquote>{item.context.quote}</blockquote>
      </details>}
      {item.statement && <p>提取表述 · {item.statement}</p>}
      <blockquote>{item.span && item.quote.includes(item.span) && item.quote !== item.span
        ? <>{item.quote.slice(0,item.quote.indexOf(item.span))}<mark>{item.span}</mark>{item.quote.slice(item.quote.indexOf(item.span)+item.span.length)}</>
        : item.quote}</blockquote>
      {item.quantities?.filter(q=>q.raw!==q.display).map((q,i)=><p key={i}>原文数值 · {q.raw} → {q.display}</p>)}
      {item.translation ? <p>{item.translation}</p> : null}
      {/^https?:[/][/]/.test(item.url) ? <a target="_blank" rel="noreferrer" href={item.url}>原始链接</a> : null}
    </article>
  )) : <p className="muted">点开一条事实，这里显示原文位置。</p>
  return <aside className={narrow ? 'drawer' : 'evidence-rail'} aria-label="证据">{body}</aside>
}
