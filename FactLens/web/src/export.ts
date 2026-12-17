import type { Report, Evidence } from './api'

export function download(extension: string, body: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([body], { type: extension === 'md' ? 'text/markdown;charset=utf-8' : 'application/json' }))
  link.download = 'FactLens.' + extension
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 2000)
}

export const tables = [
  ['data', '附录 A：关键数据及复算过程', ['时期与指标', '材料中的数值'], '尚未提取到可定位的关键数据。'],
  ['calculations', '', ['核算项目', '复算过程'], '没有足够的同口径数值可作复算。'],
  ['timeline', '', ['时间', '转折点', '影响'], ''],
  ['methods', '附录 B：研究方法对照表', ['研究方法', '衡量对象', '关键假定与局限'], '目前的证据不足以对照研究方法。'],
  ['gaps', '附录 C：尚未解决的证据缺口', ['章节', '仍待查明'], '本次未列出具体缺口。']
] as const

export function references(data: Report, rows: number[]) {
  const unique = new Map<number, Evidence>()
  for (const index of rows || []) {
    const refs = data.claims?.[index]?.evidence || []
    refs.forEach(ref => unique.set(ref.index, ref))
  }
  return [...unique.values()]
}

export function heading(data: Report, title: string) {
  const i = (data.planned?.length ? data.planned : data.chapters)?.findIndex(c => c.title === title) ?? -1
  const seq = ['一','二','三','四','五','六','七','八','九','十']
  return i >= 0 && seq[i] && data.reportTitle && !/^[一二三四五六七八九十]+、/.test(title) ? seq[i] + '、' + title : title
}

export function warnings(data: Report) {
  if (!data.planned?.length) return []
  const alerts = data.planned.filter(t => !data.chapters?.some(c => c.title === t.title))
    .map(t => '缺章 · ' + heading(data,t.title) + '（' + (t.missing || '无通过校验的段落') + '）')
  if (!data.intro) alerts.push('本次未生成可用摘要。')
  if (!data.facts?.length) alerts.push('未提取到通过校验的原子事实。正文引用可逐段查阅。')
  else if (data.factSummary?.some(t => !t.count)) alerts.push('有候选原子事实的章节为 ' + data.factSummary.filter(t=>t.count).length + '/' + data.factSummary.length + '，其余章节请查阅段落引文。')
  if (!data.review?.completed) alerts.push('全文读者审稿未完成。')
  return alerts
}

export function sections(data: Report) {
  const chapters = data.chapters || []
  const first = chapters[0]?.paragraphs[0]
  if (!first || !data.intro || first.text !== data.intro) return chapters
  return [{title:'摘要与核心发现', paragraphs:[first]}, {...chapters[0], paragraphs:chapters[0].paragraphs.slice(1)}, ...chapters.slice(1)]
}

export function markdown(data: Report) {
  const refs = (list: Evidence[]) => list.map(e => ' [' + (e.index+1) + ']').join('')
  const table = (lines: readonly (readonly string[])[]) => lines.map(line => '| ' + line.map(cell => String(cell).replaceAll('|','\\|').replaceAll('\n',' ')).join(' | ') + ' |').join('\n')
  const out = ['# ' + (data.reportTitle || data.q), data.edition || '', ...warnings(data).map(line => '> ' + line)]
  const example = data.example
  for (const chapter of sections(data)) {
    out.push('## ' + heading(data,chapter.title))
    for (const p of chapter.paragraphs) out.push(p.text + refs(p.evidence))
    if (example && chapter.title === data.chapters?.[0]?.title) {
      out.push('### ' + example.title, example.note, table([example.head,example.head.map(()=>'---'),...example.lines]), example.body)
    }
  }
  if (data.appendices && Object.keys(data.appendices).length) for (const [key,title,head,empty] of tables) {
    if (title) out.push('## '+title)
    const lines = (data.appendices[key] || []).filter(r => r.cells).map(r => {
      const cells = [...r.cells]
      cells[cells.length-1] += refs(references(data,r.rows))
      return cells
    })
    if (lines.length) out.push(table([head,head.map(()=>'---'), ...lines]))
    else if (empty) out.push(empty)
  }
  out.push('## 参考文献')
  for (const s of data.sources || []) out.push('['+(s.index+1)+'] '+s.title+' · '+s.kind+' '+s.url)
  return out.join('\n\n')+'\n'
}
