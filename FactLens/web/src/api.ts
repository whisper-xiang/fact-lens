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
  repairOffer?: {titles:string[]; estimate:{total:number}} | null
  reviewOffer?: Offer | null
  resumeOffer?: { target: string; chapters: number; searched: number; drafted: number; repeatGather: boolean } | null
  outcomes?: Record<string, number> | null
  budget?: { limit: number | null; spent: number | null; remaining: number | null; basis?: string } | null
  cost?: { requests: number; failed: number; elapsed_ms: number; input_tokens: number; output_tokens: number }
  checkpoints?: { stage: string; status: string }[]
  actions?: string[]
  reportReady?: boolean
}

async function read<T>(path: string): Promise<T> {
  const res = await fetch(path)
  if (!res.ok) throw new Error(String(res.status))
  return res.json() as Promise<T>
}

export type Evidence = { index: number; quote: string; passageId?: string; page?: number; start?: number; end?: number; more?: Evidence[] }
export type ReportChapter = { title: string; paragraphs: { text: string; evidence: Evidence[] }[] }
export type Source = { libraryVersion?: string; index: number; title: string; url: string; kind: string; quote: string }
export type Report = {
  reportTitle?: string
  intro?: string
  planned?: {title:string; missing?:string}[]
  claims?: { text: string; type: string; verdict?: string; evidence: Evidence[] }[]
  quality?: { name: string; passed: boolean }[]
  factSummary?: { title:string; count:number; rejected:Record<string,number> }[]
  facts?: { claim: string; origin?: string; sources?: { doc: number; quote: string; title?: string; kind?: string; offset?: number }[] }[]
  prewrite?: {
    excerpts: Record<string, { title: string; quote: string }>
    documents: number; cards: number; comparisons: number; facts: number; notes: string[]
    chapters: { title: string; direct: number; gaps: string[]; comparisons: { kind: string; reason: string; ids: string[] }[] }[]
    searches: { chapter: number; query: string; engine: string; status: string }[]
  }
  libraryStats?: { matched: number; added: number; upgraded: number; shared: number; used: number }
  appendices?: Record<string, { cells: string[]; rows: number[] }[]>
  example?: { title: string; note: string; head: string[]; lines: string[][]; body: string }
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
  origin?: { snapshot_id?: string; search_id?: string; supplements?: { reason: string; at: string }[] } | null
  cost?: { requests: number; failed: number; input_tokens: number; output_tokens: number }
  updates?: { paragraph: number; quote: string; reason: string }[]
}

export type Flags = { fact_search?: boolean; from_search?: boolean; writeback?: boolean }
export const config = () => read<{ flags?: Flags }>('/config')

export type SearchFact = { change?: string; id: string; text: string; status: string; kind: string; place?: string; period?: string; members?: number; provenance?: { chains:number; documents:number; direct:number; linked:number; unknown:number; judgment:string }; evidence: number }
export type Overview = {
  order: string[]; core: string[]; numbers: string[]; events: string[]; replies: string[]
  issues: {ids:string[]; reason:string}[]; gaps:string[]
  info: Record<string,{source:string; reasons:string[]; day:string; attributed:boolean}>
}
type OriginMetrics = {documents:number; publishers:number; total:number; covered:number; covered_ids:string[]; missing:string[]; pairs:{fact:string; versions:string[]}[]}
type TraceLead = {name:string; quote:string; fact:string; url:string; start:number}
type OriginalPage = {url:string; parent:string; version:string; kind:string; issuer:string; format:string; date:string; title:string; quote:string; basis?:string}
export type SnapshotFacts = {
  origins?: {state:string; coverage?: {
    before:OriginMetrics; after:OriginMetrics; hops:number[]; new_pairs:number; new_publishers:number
    added:{version:string; issuer:string; reason:string; depth?:number}[]
  }; acquisition?: {
    pages:number; rooms:string[]
    channels:{channel:string; status:string; count:number}[]
    attempts:{url:string; label:string; status:string; kind:string; depth?:number; path?:string[]}[]
    retrieved:OriginalPage[]
    reclassified?:OriginalPage[]
    actors?:{engine?:string; fallback?:string; raw?:number; name:string; role:string; query:string; state:string; hits:number; url:string; context:string}[]
    actor_attempts?:{detail?:{method?:string; byline?:string; date_basis?:string; stamp?:string; characters?:number; resolved?:string}
      reference?:{url:string; date:string}; parent?:string; engine?:string; url:string; label:string; status:string; kind:string; actor:string}[]
  }; matches:{kind:string; issuer:string; fact:string; url:string; title:string; version:string; quote:string; fresh:boolean; target?:TraceLead}[]}
  overview?: Overview
  snapshot_id: string
  reading?: {documents:number; complete:number; unread:number}
  recall?: {before:number; added:number; reinforced:number}
  sources?: {id:string; unread?:[number,number][]; title:string; publisher:string; region:string; language:string; url:string; time:string; count:number}[]
  queries?: string[]
  as_of?: string
  partial?: boolean
  followup?: {targets?:TraceLead[]; candidates?:{url:string; title:string; status:string}[]; state:string; initial:number; before:string[]; after:string[]; queries?:string[]; hits?:number; read?:number; selected?:number; revisited?:number; added?:number; reinforced?:number; evidence?:number}
  facts: SearchFact[]
  clues: { title: string; url?: string; reason: string; channel?: string }[]
  failures: string[]
  gaps: string[]
  stats?: { split_count?:number; split_added?:number; split_state?:string; source_links?:number; traced?:number; passages?:number; evidence_links?:number; direct_publishers?:number; before_merge?: number; merged_groups?: number; merge_state?: string; foreign?: number; local?: number; languages?: Record<string, number>; chains?: number; readable?: number; independent?: number; publishers?: number; unknown_region?: number }
  edges?: { edge_id: string; from_fact?: string; to_fact?: string; kind: string }[]
}
export type FactEvidence = { fact_id: string; items: { quantities?:{raw:string; display:string}[]; recalled?:boolean; round?:number; revisited?:boolean; context?:{start:number;end:number;quote:string}; parent?:string; span?:string; trace?:{publisher:string; byline:string; kind:string; origin:string; basis:string; links:{kind:string;basis:string;peer:string;url:string}[]}; statement?: string; quote: string; translation?: string; url: string; time: string; role: string; speaker?: string; language?: string }[] }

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

export type Chapter = { id: string; title: string }
export type OutlineDraft = { q: string; title: string; thread: string; warning: string; chapters: Chapter[]; duplicate?: boolean }

function planKey(q: string, fresh: boolean) {
  const raw = sessionStorage.getItem('fl-plan')
  let saved: { q?: string; key?: string } = {}
  try { saved = raw ? JSON.parse(raw) as { q?: string; key?: string } : {} } catch { saved = {} }
  if (!fresh && saved.q === q && saved.key) return saved.key
  const key = crypto.randomUUID()
  sessionStorage.setItem('fl-plan', JSON.stringify({ q, key }))
  return key
}

export async function draftOutline(q: string, fresh: boolean) {
  const res = await fetch('/api/v2/outlines', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': planKey(q, fresh) },
    body: JSON.stringify({ q }),
  })
  if (!res.ok) throw new Error(String(res.status))
  return res.json() as Promise<OutlineDraft>
}

export async function startRun(q: string, outline: Chapter[] | null) {
  const name = 'fl-run-new'
  let key = sessionStorage.getItem(name)
  if (!key) {
    key = crypto.randomUUID()
    sessionStorage.setItem(name, key)
  }
  const res = await fetch('/api/v2/runs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: JSON.stringify({ q, outline }),
  })
  if (!res.ok && res.status !== 202) throw new Error(String(res.status))
  const job = await res.json() as { id?: string; state?: string }
  if (job.id) sessionStorage.removeItem(name)
  return job
}

function idempotency(name: string) {
  let key = sessionStorage.getItem(name)
  if (!key) {
    key = crypto.randomUUID()
    sessionStorage.setItem(name, key)
  }
  return key
}

export async function startSearch(q: string, days: number, languages: string[], budget: number, followup = true) {
  const key = idempotency('fl-search-' + JSON.stringify([q,days,languages,budget,followup]))
  const res = await fetch('/api/v2/searches', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: JSON.stringify({ q, window: days ? { days } : {}, languages, followup, max_model_requests: budget, max_requests: 12 }),
  })
  if (!res.ok && res.status !== 202) throw new Error(String(res.status))
  const value = await res.json()
  if (value.id) sessionStorage.removeItem('fl-search-' + JSON.stringify([q,days,languages,budget,followup]))
  return value
}

export const searchJob = (id: string) => read<{ id: string; q: string; state: string; stage?: string; snapshot_id?: string; budget?: { limit: number; spent: number }; cost?: { requests: number; input_tokens: number; output_tokens: number }; channels?: { requests: number; hits: number; failed: number } }>(`/api/v2/searches/${id}`)
export const snapshotFacts = (id: string) => read<SnapshotFacts>(`/api/v2/snapshots/${id}/facts`)
export const factEvidence = (id: string, snapshot: string) => read<FactEvidence>(`/api/v2/facts/${id}/evidence?snapshot=${snapshot}`)

export async function researchFromSnapshot(snapshot: string, factIds: string[], relationIds: string[], question: string): Promise<{ id?: string; state?: string }> {
  const key = idempotency('fl-from-' + snapshot + factIds.join(','))
  const res = await fetch('/api/v2/research/from-snapshot', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: JSON.stringify({ snapshot_id: snapshot, fact_ids: factIds, relation_ids: relationIds, question, allow_supplement: false, max_model_requests: 2 }),
  })
  if (res.status === 409 || res.status === 422) return res.json() as Promise<{ id?: string; state?: string }>
  if (!res.ok && res.status !== 202) throw new Error(String(res.status))
  const job = await res.json() as { id?: string; state?: string }
  if (job.id) sessionStorage.removeItem('fl-from-' + snapshot + factIds.join(','))
  return job
}

export async function rereview(target: string, repair = false, paragraphs?: number[]) {
  const name = (repair ? 'fl-repair-' : 'fl-review-') + target + (paragraphs ? '-' + paragraphs.join('.') : '')
  let key = sessionStorage.getItem(name)
  if (!key) {
    key = crypto.randomUUID()
    sessionStorage.setItem(name, key)
  }
  const res = await fetch('/api/v2/runs/' + target + (repair ? '/repair' : '/revisions'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: JSON.stringify(paragraphs ? { paragraphs } : {}),
  })
  if (!res.ok) throw new Error(String(res.status))
  return res.json() as Promise<{ id?: string; state?: string }>
}
