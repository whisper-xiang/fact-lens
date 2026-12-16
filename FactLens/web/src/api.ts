export type Job = { id: string; q: string; created: string; state: string; stage: string }

export type Step = { at: string; text: string }

export type Offer = {
  target: string
  basis: string
  failedStep?: string
  retained: { chapters: number; paragraphs: number; citations: number }
  estimate: { total: number; reader: number; verifyBatches: number; appendix: number }
  remaining: number | null
  note: string
}

export type Progress = {
  id?: string
  q?: string
  created?: string
  state: string
  stage?: string
  parent?: string | null
  steps?: Step[]
  brief?: {
    docs?: number
    read?: number
    questions?: { question: string; alternatives?: string[] }[]
    gaps?: string[]
    queries?: string[]
  } | null
  reviewOffer?: Offer | null
  resumeOffer?: { target: string; chapters: number; searched: number; drafted: number; repeatGather: boolean } | null
  outcomes?: Record<string, number> | null
  budget?: { limit: number | null; spent: number | null; remaining: number | null; basis?: string } | null
  checkpoints?: { stage: string; status: string }[]
  actions?: string[]
  reportReady?: boolean
}

async function read<T>(path: string): Promise<T> {
  const res = await fetch(path)
  if (!res.ok) throw new Error(String(res.status))
  return res.json() as Promise<T>
}

export type Evidence = { index: number; quote: string }
export type ReportChapter = { title: string; paragraphs: { text: string; evidence: Evidence[] }[] }
export type Source = { index: number; title: string; url: string; kind: string; quote: string }
export type Report = {
  id?: string
  q?: string
  state: string
  ready?: boolean
  edition?: string
  chapters?: ReportChapter[]
  sources?: Source[]
  gaps?: string[]
  parent?: string | null
  compare?: { kept: number; added: string[]; removed: string[]; citations: { added: string[]; removed: string[] } } | null
  review?: { completed: boolean; issues: string[] }
  outcomes?: Record<string, number> | null
}

export const jobs = () => read<Job[]>('/jobs')
export const progress = (id: string) => read<Progress>('/api/v2/runs/' + id)
export const report = (id: string) => read<Report>('/api/v2/reports/' + id)

export async function cancelRun(target: string) {
  const res = await fetch('/api/v2/runs/' + target + '/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: '{}',
  })
  if (!res.ok && res.status !== 202) throw new Error(String(res.status))
  return res.json() as Promise<{ id?: string; state?: string }>
}

export async function resumeRun(target: string) {
  const name = 'fl-resume-' + target
  let key = sessionStorage.getItem(name)
  if (!key) {
    key = crypto.randomUUID()
    sessionStorage.setItem(name, key)
  }
  const res = await fetch('/api/v2/runs/' + target + '/resume', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: '{}',
  })
  if (!res.ok) throw new Error(String(res.status))
  sessionStorage.removeItem(name)
  return res.json() as Promise<{ id?: string; state?: string }>
}

export async function rereview(target: string) {
  const name = 'fl-review-' + target
  let key = sessionStorage.getItem(name)
  if (!key) {
    key = crypto.randomUUID()
    sessionStorage.setItem(name, key)
  }
  const res = await fetch('/api/v2/runs/' + target + '/revisions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: '{}',
  })
  if (!res.ok) throw new Error(String(res.status))
  return res.json() as Promise<{ id?: string; state?: string }>
}
