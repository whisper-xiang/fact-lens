import { Studies } from './Studies'
import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { cancelRun, jobs, progress, rereview, resumeRun, type Progress } from './api'
import { PHASES, elapsed, phaseOf } from './phases'
import { OutlineEditor } from './Outline'
import { SearchHome, SearchResult } from './Search'
import { Library, Quick } from './Workspace'
import { ReportView } from './Reader'
import { config } from './api'

const LABELS: Record<string, string> = {
  running: '进行中', done: '已完成', partial: '待复审', interrupted: '已中断', error: '已中断', cancelled: '已取消', queued: '排队',
}
const STAGES: Record<string, string> = { reader: '全文审读', verify: '事实审稿', appendix: '研究附录' }
const STATUS: Record<string, string> = {
  queued: '排队', running: '进行中', succeeded: '完成', failed: '失败', unknown: '结果未知', skipped: '已跳过',
}
const FAILURES = ['未检出', '未读到', '模型失败', '校验丢弃', '审稿排除']

function useRoute() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const onHash = () => setHash(location.hash)
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  useEffect(() => {
    if (hash === '#trial' || hash === '#essay') location.replace('/legacy' + hash)
    window.scrollTo(0, 0)
  }, [hash])
  const report = hash.match(/^#report-([a-f0-9]{32})$/)?.[1] || ''
  const run = hash.match(/^#run-([a-f0-9]{32})$/)?.[1] || ''
  const studies = hash.match(/^#studies-([a-f0-9]{32})$/)?.[1] || ''
  const search = hash.match(/^#search-([a-f0-9]{32})$/)?.[1] || ''
  const topic = new URLSearchParams(hash.split('?')[1] || '').get('q') || ''
  return { report, run, studies, search, topic, library: hash === '#library', quick: hash === '#quick', outline: hash.startsWith('#outline'), finder: hash === '#search' || hash.startsWith('#search?'), id: report || run || studies }
}

function when(created: string) {
  return created ? created.slice(5, 16).replace('T', ' ') : ''
}

export function App() {
  const route = useRoute()
  const id = route.id
  const client = useQueryClient()
  function onStart(next: string) {
    location.hash = '#run-' + next
    void client.invalidateQueries({ queryKey: ['jobs'] })
  }
  const settings = useQuery({ queryKey: ['config'], queryFn: config })
  const factSearch = !!settings.data?.flags?.fact_search
  const fromSearch = !!settings.data?.flags?.from_search
  const list = useQuery({
    queryKey: ['jobs'],
    queryFn: jobs,
    refetchInterval: query => (query.state.data || []).some(job => job.state === 'running') ? 2500 : false,
  })
  return (
    <>
      <aside>
        <a className="logo" href="/">FactLens</a>
        {factSearch ? <a className="primary" href="#search">搜索事实</a> : null}
        <a className={factSearch ? 'quiet' : 'primary'} href="#outline">＋ 新研究</a>
        <small>最近研究</small>
        <div className="list">
          {(list.data || []).map(job => (
            <button key={job.id} className={job.id === id ? 'current' : ''} onClick={() => { location.hash = (job.state === 'done' ? '#report-' : '#run-') + job.id }}>
              {job.q}
              <small>{when(job.created)} · {LABELS[job.state] || job.stage || '研究'}</small>
            </button>
          ))}
        </div>
        <a className="quiet" href="#library">本地资料库</a>
        <a className="quiet" href="#quick">快速研究与材料导入</a>
        <a className="quiet" href="/sample">八章样稿</a>
        <a className="quiet" href="/legacy">经典版</a>
      </aside>
      <main>
        <div className={route.report || route.search ? 'sheet reading' : 'sheet'}>
          {list.isError ? <p>进度暂时读不到。请从本机服务打开这一页。</p>
            : route.report ? <ReportView key={route.report} id={route.report} />
            : route.studies ? <Studies key={route.studies} id={route.studies} />
            : route.library ? <Library />
            : route.quick ? <Quick />
            : route.run ? <Run key={route.run} id={route.run} onReview={onStart} />
            : route.search && factSearch ? <SearchResult key={route.search} id={route.search} fromSearch={fromSearch} onResearch={onStart} />
            : factSearch && !route.outline ? <SearchHome initial={route.topic} fromSearch={fromSearch} />
            : <OutlineEditor key={route.topic} onStart={onStart} initial={route.topic} searchEnabled={factSearch} />}
        </div>
      </main>
    </>
  )
}

function Run({ id, onReview }: { id: string; onReview: (id: string) => void }) {
  const client = useQueryClient()
  const view = useQuery({
    queryKey: ['run', id],
    queryFn: () => progress(id),
    refetchInterval: query => query.state.data?.state === 'running' ? 2500 : false,
  })
  const review = useMutation({
    mutationFn: ({target, repair}: {target: string; repair?: boolean}) => rereview(target,repair),
    onSuccess: job => { if (job.state === 'busy') return; if (job.id) onReview(job.id) },
  })
  const cancel = useMutation({
    mutationFn: (target: string) => cancelRun(target),
    onSuccess: job => {
      if (!job.id) return
      void client.invalidateQueries({ queryKey: ['run', job.id] })
      void client.invalidateQueries({ queryKey: ['jobs'] })
    },
  })
  const resume = useMutation({
    mutationFn: (target: string) => resumeRun(target),
    onSuccess: job => {
      if (job.state === 'busy') return
      if (job.id) {
        void client.invalidateQueries({ queryKey: ['run', job.id] })
        onReview(job.id)
      }
    },
  })
  if (view.isError) return <p>没有读到这次研究。</p>
  if (!view.data) return <p className="muted">正在读取进度…</p>
  const notice = review.data?.state === 'busy' || resume.data?.state === 'busy' ? '已有研究正在运行。' : review.isError ? '复审没有提交。' : resume.isError ? '继续没有提交。' : cancel.isError ? '取消没有提交。' : ''
  return <Detail job={view.data} busy={review.isPending || resume.isPending || cancel.isPending} notice={notice} onReview={(target, repair) => review.mutate({target,repair})} onResume={target => resume.mutate(target)} onCancel={target => cancel.mutate(target)} />
}

function Detail({ job, busy, notice, onReview, onResume, onCancel }: { job: Progress; busy: boolean; notice: string; onReview: (id: string, repair?: boolean) => void; onResume: (id: string) => void; onCancel: (id: string) => void }) {
  const steps = job.steps || []
  const live = job.state === 'running'
  useClock(live)
  const phase = steps.length ? phaseOf(steps[steps.length - 1].text) : -1
  const offer = job.reviewOffer
  const resume = job.resumeOffer
  const counts = FAILURES.filter(name => job.outcomes?.[name])
  return (
    <>
      <div className="row">
        <small>{live ? '深度研究进行中' : LABELS[job.state || ''] || '研究未完成'}</small>
        {live && job.created ? <small className="push">已进行 {elapsed(job.created)}</small> : null}
      </div>
      <h1>{job.q || '未命名研究'}</h1>
      {job.cost ? <p className="muted">已记录模型请求 {job.cost.requests} 次 · 输入 {job.cost.input_tokens} · 输出 {job.cost.output_tokens}{job.cost.failed ? ' · 失败 ' + job.cost.failed : ''}</p> : null}
      <div className="phases">
        {PHASES.map((name, index) => <span key={name} className={index === phase ? 'now' : index < phase ? 'done' : ''}>{name}</span>)}
      </div>
      {job.checkpoints?.length ? <p className="muted">{job.checkpoints.map(step => (STAGES[step.stage] || step.stage) + ' ' + (STATUS[step.status] || step.status)).join('　·　')}</p> : null}
      <ol className="steps" aria-live="polite">
        {steps.map((step, index) => {
          const last = index === steps.length - 1
          return (
            <li key={step.at + step.text} className={last ? (live ? 'now' : 'stop') : 'done'}>
              <span>{step.text}{last && live ? <i /> : null}</span>
              {step.at ? <time>{step.at.slice(11, 19)}</time> : null}
            </li>
          )
        })}
      </ol>
      <Brief job={job} />
      {counts.length ? <p className="muted outcomes">{counts.map((name, index) => <span key={name}>{(index ? '　·　' : '') + name + ' ' + job.outcomes?.[name]}</span>)}</p> : null}
      <p className="muted">{live ? '可以离开页面，从左侧回到这里。刷新不会重新提交。' : (job.stage || '')}</p>
      {live && job.id ? (
        <div className="panel">
          <b>取消研究</b>
          <p>停止还没开始的检索和写作。已经完成的章节会保留。</p>
          <button type="button" disabled={busy} onClick={() => onCancel(job.id || '')}>取消研究</button>
          {notice ? <p className="muted">{notice}</p> : null}
        </div>
      ) : null}
      {job.repairOffer && job.id && <div className="panel">
        <b>补写缺章 · {job.repairOffer.titles.join('、')}</b>
        <p>复用本次收录的原文，重新提取缺章事实、补写正文，再审读全篇、核查改动并更新附录。最多调用模型 {job.repairOffer.estimate.total} 次，另存为新版本。</p>
        <button className="primary" disabled={busy} onClick={() => onReview(job.id!,true)}>仅补写缺章</button>
      </div>}
      {resume?.target ? (
        <div className="panel">
          <b>从断点继续</b>
          <p>{'已检索 ' + resume.searched + '/' + resume.chapters + ' 章，已写完 ' + resume.drafted + ' 章。' + (resume.repeatGather ? '初检未完成，继续会重新检索。' : '不重复已完成的章节检索，不重写已完成的章节。未完成的章节会重新请求。')}</p>
          <button className="primary" type="button" disabled={busy} onClick={() => onResume(resume.target)}>从断点继续</button>
          {notice ? <p className="muted">{notice}</p> : null}
        </div>
      ) : null}
      {offer?.target ? (
        <div className="panel">
          <b>仅重做审稿</b>
          <p>{(offer.failedStep ? '失败步骤　' + offer.failedStep + '。' : '') + '已保留 ' + offer.retained.chapters + ' 章、' + offer.retained.paragraphs + ' 段、' + offer.retained.citations + ' 份引用。' + (offer.basis === '成稿' ? '基于成稿复审，未恢复原草稿。' : '引用已保存的分章草稿与证据。')}</p>
          <p>{'预计最多 ' + offer.estimate.total + ' 次模型请求。' + (offer.remaining == null ? '剩余预算未知。' : '剩余 ' + offer.remaining + ' 次。') + '不重新检索，不改写未变章节。'}</p>
          <button className="primary" type="button" disabled={busy} onClick={() => onReview(offer.target)}>仅重做审稿</button>
          {notice ? <p className="muted">{notice}</p> : null}
        </div>
      ) : null}
      {job.reportReady && job.id ? <p className="jumps"><a className="back" href={'#report-' + job.id}>阅读报告</a><a className="back" href={'/legacy#run-' + job.id}>打开原报告</a></p> : null}
    </>
  )
}

function useClock(live: boolean) {
  const [, setTick] = useState(0)
  useEffect(() => {
    if (!live) return
    const timer = window.setInterval(() => setTick(value => value + 1), 1000)
    return () => window.clearInterval(timer)
  }, [live])
}

function Brief({ job }: { job: Progress }) {
  const brief = job.brief
  if (!brief) return null
  return (
    <div>
      {brief.docs ? <p className="muted">已收录 {brief.docs} 份{brief.read ? ' · 直接读到正文 ' + brief.read + ' 份' : ''}</p> : null}
      {brief.questions?.length ? <div><b>已形成的研究问题</b><ol>{brief.questions.map(item => <li key={item.question}>{item.question}{item.alternatives?.length ? <small className="muted">待检验：{item.alternatives.join('；')}</small> : null}</li>)}</ol></div> : null}
      {brief.gaps?.length ? <div><b>仍缺的证据</b><ol>{brief.gaps.map(gap => <li key={gap}>{gap}</li>)}</ol></div> : null}
      {brief.queries?.length ? <p className="muted">检索词　{brief.queries.join('　·　')}</p> : null}
    </div>
  )
}
