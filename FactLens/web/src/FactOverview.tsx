import type { Overview, SearchFact } from './api'

const sections = [
  ['core','核心事实','暂缺有可定位证据的核心结果。'],
  ['numbers','关键数据','暂无适合单列的数据。'],
  ['events','最新进展','没有可核对的近期事件日期。'],
  ['replies','各方回应','暂无可定位的回应。'],
] as const

export function FactOverview({ overview, facts, active, open }: {
  overview: Overview; facts: SearchFact[]; active: string; open: (id:string)=>void
}) {
  const byId = new Map(facts.map(f=>[f.id,f]))
  function entry(id:string, showDate=false) {
    const f = byId.get(id)
    if (!f) return null
    const info = overview.info[id]
    return <button key={id} type="button" className="brief-item" aria-pressed={active===id} onClick={()=>open(id)}>
      {showDate && <time>{info.day}</time>}
      <span>{f.text}</span>
      <small>{[f.kind, info.attributed ? '报道转述' : '', info.source, '证据 '+f.evidence].filter(Boolean).join(' · ')} ↗</small>
    </button>
  }
  return <section className="brief" aria-label="事实概览">
    {sections.map(([key,label,empty])=><section key={key} data-group={key}>
      <h2>{label}</h2>
      {overview[key].length ? overview[key].map(id=>entry(id,key==='events')) : <p className="muted">{empty}</p>}
    </section>)}
    <section data-group="issues"><h2>存在争议的主张</h2>
      {!overview.issues.length && <p className="muted">尚未识别可直接比较的分歧。</p>}
      {overview.issues.map(({reason,ids})=><div key={ids.join('-')}><b>{reason}</b>{ids.map(id=>entry(id))}</div>)}
    </section>
    <section data-group="gaps"><h2>证据缺口</h2>
      {overview.gaps.length ? <ul>{overview.gaps.map(g=><li key={g}>{g}</li>)}</ul> : <p className="muted">快照未记录缺口，覆盖情况仍需核查。</p>}
    </section>
  </section>
}
