import { useEffect, useRef, useState } from 'react'
import { draftOutline, startRun, type Chapter } from './api'

function requests(count: number) {
  return 10 + 3 * count + Math.ceil((count * 10 + 1) / 10)
}

export function ModeLinks({ mode, topic }: { mode: 'search' | 'research'; topic: string }) {
  const query = topic.trim() ? '?q=' + encodeURIComponent(topic.trim()) : ''
  return (
    <div className="row modes" role="tablist" aria-label="工作模式">
      <a role="tab" aria-selected={mode === 'search'} href={'#search' + query}>事实搜索</a>
      <a role="tab" aria-selected={mode === 'research'} href={'#outline' + query}>深度研究</a>
    </div>
  )
}

export function OutlineEditor({ onStart, initial = '', searchEnabled = false }: { onStart: (id: string) => void; initial?: string; searchEnabled?: boolean }) {
  const [topic, setTopic] = useState(initial)
  const [chapters, setChapters] = useState<Chapter[]>([])
  const [heading, setHeading] = useState('')
  const [thread, setThread] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const focusId = useRef('')

  useEffect(() => {
    if (!focusId.current) return
    document.getElementById('ch-' + focusId.current)?.focus()
    focusId.current = ''
  }, [chapters])

  async function plan(fresh: boolean) {
    const q = topic.trim()
    if (!q || busy) return
    setBusy(true)
    setNotice('正在拟定目录，尚未启动全文研究…')
    try {
      const draft = await draftOutline(q, fresh)
      setChapters(draft.chapters.map(item => ({ id: item.id, title: item.title })))
      setHeading(draft.title || '')
      setThread(draft.thread || '')
      setNotice(draft.warning || '')
    } catch {
      setNotice('目录生成失败，请检查本地服务。')
    } finally {
      setBusy(false)
    }
  }

  function move(index: number, delta: number) {
    const next = index + delta
    if (next < 0 || next >= chapters.length) return
    focusId.current = chapters[index].id
    setChapters(list => {
      const copy = list.slice()
      const [item] = copy.splice(index, 1)
      copy.splice(next, 0, item)
      return copy
    })
  }

  function add() {
    if (chapters.length >= 10) return
    const id = crypto.randomUUID().replace(/-/g, '')
    focusId.current = id
    setChapters(list => [...list, { id, title: '' }])
  }

  function remove(index: number) {
    if (chapters.length <= 2) return
    focusId.current = (chapters[index - 1] || chapters[index + 1])?.id || ''
    setChapters(list => list.filter((_, item) => item !== index))
  }

  async function submit() {
    const q = topic.trim()
    const titles = chapters.map(item => item.title.trim())
    if (!q) { setNotice('请补充主题'); return }
    if (titles.length && (titles.length < 2 || titles.some(title => !title) || new Set(titles).size !== titles.length)) {
      setNotice('请填写不同的章名。')
      return
    }
    setBusy(true)
    setNotice('正在提交研究…')
    try {
      const job = await startRun(q, chapters.length ? chapters.map((item, index) => ({ id: item.id, title: titles[index] })) : null)
      if (job.state === 'busy') { setNotice('已有深度研究正在运行，点击侧栏查看。'); return }
      if (!job.id) throw new Error('missing')
      onStart(job.id)
    } catch {
      setNotice('研究没有提交。')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      {searchEnabled ? <ModeLinks mode="research" topic={topic} /> : null}
      <h1>{chapters.length ? "编辑目录" : "你想了解什么？"}</h1>
      <p className="muted">从中英文公开资料和本地原文中查证。可以直接研究，也可以先调整章节。</p>
      <form onSubmit={event => { event.preventDefault(); void submit() }}>
        <input className="topic" aria-label="研究主题" maxLength={200} placeholder="输入主题，查找事实、观点与原始证据" value={topic} onChange={event => { setTopic(event.target.value); setChapters([]); setHeading(''); setThread(''); setNotice('') }} required />
        <div className="row">
          <button type="button" disabled={busy || !topic.trim()} onClick={() => void plan(chapters.length > 0)}>{chapters.length ? '重新拟定' : '拟定目录'}</button>
          <button className="primary push" type="submit" disabled={busy || !topic.trim()}>{chapters.length ? "按目录研究" : "开始深度研究"}</button>
        </div>
        {heading ? <p><b>{heading}</b></p> : null}
        {thread ? <p className="muted">{thread}</p> : null}
        {chapters.length ? (
          <ol className="chapters">
            {chapters.map((chapter, index) => (
              <li key={chapter.id}>
                <input id={'ch-' + chapter.id} aria-label={'第 ' + (index + 1) + ' 章标题'} maxLength={60} placeholder="输入章名" value={chapter.title} onChange={event => setChapters(list => list.map(item => item.id === chapter.id ? { ...item, title: event.target.value } : item))} />
                <button type="button" aria-label={'上移 ' + (chapter.title || '未命名章节')} disabled={index === 0} onClick={() => move(index, -1)}>↑</button>
                <button type="button" aria-label={'下移 ' + (chapter.title || '未命名章节')} disabled={index === chapters.length - 1} onClick={() => move(index, 1)}>↓</button>
                <button type="button" aria-label={'删除 ' + (chapter.title || '未命名章节')} disabled={chapters.length <= 2} onClick={() => remove(index)}>×</button>
              </li>
            ))}
          </ol>
        ) : null}
        {chapters.length ? (
          <div className="row">
            <button type="button" disabled={busy || chapters.length >= 10} onClick={add}>添加章节</button>
            <small className="muted">{chapters.length + ' 章 · 本次研究最多 ' + requests(chapters.length) + ' 次模型请求'}</small>
          </div>
        ) : null}
        <p role="status">{notice}</p>
      </form>
    </>
  )
}
