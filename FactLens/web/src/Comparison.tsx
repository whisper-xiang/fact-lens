export type Span = {pid:string; page:number|null; start:number; end:number; text:string}
type Side = {doc:number; method:string; assumption:string; span:Span; reference?:Span & {work:string}}
export type Series = {
  metric:string; unit:string; diffUnit:string; sameDocument:boolean; sameWork:boolean
  a:Side; b:Side; values:{year:string;left:string;right:string;delta:string}[]
}

function scope(row:Series) {
  return [row.sameDocument?'同一文献内的两组估算':'不同文献中的同名指标',row.sameWork?'两处注释指向同一著作，不能作为独立验证':'是否独立仍需核对'].join(' · ')
}

function formula(row:Series,v:Series['values'][number]) {
  return '|'+v.right+' − '+v.left+'| = '+v.delta+' '+row.diffUnit
}

export function seriesMarkdown(row:Series) {
  const out=['## '+row.metric+' · 估算对照',scope(row)]
  for(const [i,s] of [row.a,row.b].entries()) {
    out.push('### '+(i?'乙':'甲')+' · 来源 ['+s.doc+']',s.method,s.assumption,
      '> '+s.span.text.replaceAll('\n','\n> '),s.reference?.text || '')
  }
  for(const v of row.values)out.push(v.year+'（'+row.unit+'） '+formula(row,v))
  out.push('只复算两组已公布结果的绝对差额，未重建原始估算。')
  return out.filter(Boolean)
}

export function SeriesPanel({row}:{row:Series}) {
  return <section className="panel comparison">
    <small>归档原文自动匹配 · {scope(row)}</small>
    <h2>{row.metric}的两种估算</h2>
    <div className="sides">
      {[row.a,row.b].map((s,i)=><div key={s.span.pid}>
        <strong>{i?'乙':'甲'} · 来源 [{s.doc}]</strong>
        <p>{s.method}</p>
        {s.assumption && <p className="assumption">{s.assumption}</p>}
        <details><summary>查看计算依据</summary>
          <blockquote><small className="muted">{s.span.page?'第 '+s.span.page+' 页 · ':''}字符 [{s.span.start}, {s.span.end})</small>{s.span.text}</blockquote>
        </details>
        {s.reference && <small>{s.reference.text}</small>}
      </div>)}
    </div>
    <div className="scroll"><table>
      <thead><tr><th>年份</th><th>甲（{row.unit}）</th><th>乙（{row.unit}）</th><th>绝对差额</th></tr></thead>
      <tbody>{row.values.map(v=><tr key={v.year}>
        <td>{v.year}</td><td>{v.left}</td><td>{v.right}</td><td>{formula(row,v)}</td>
      </tr>)}</tbody>
    </table></div>
    <small>仅核对公布结果之差。若要复现各自的估算，还需原始数据、完整公式和扣除项。</small>
  </section>
}
