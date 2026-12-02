/** Клиент API карточек (api.py). В разработке запросы идут через прокси Vite, в Docker — через nginx. */

export type CardState = 'inbox' | 'deep' | 'deep_running' | 'deep_done' | 'deep_failed' | 'archived'
export type Stack = 'inbox' | 'deep' | 'archive'
export type CardAction = 'deep' | 'archive' | 'restore' | 'retry'

export interface Src { id: number | null; kind: string; title: string; url: string }

export interface Verdict {
  fit?: number; best_fit?: number; skills?: string; money?: string; time?: string; local?: string; why?: string
  payout?: string; adapted?: string; adapted_fit?: number | null
}
export interface ReportT {
  summary: string; steps: { step: string; cost: string; time: string }[]
  cases: { source: number; what: string; result: string }[]
  budget: string; risks: string; local: string; verdict: string; next_action: string; sources: Src[]
}
export interface PlanT {
  headline: string; validation: string[]; mvp: string; weeks: { title: string; tasks: string[] }[]
  pricing: string; channels: string[]; competitors: { name: string; note: string; source: number }[]
  metrics: string; risks: string[]; budget: string; sources: Src[]
}
export interface Card {
  id: number; niche: string; method: string; income: string; credibility: number | null; fit: number | null
  takeaway: string; state: CardState; created_at: string | null; swiped_at: string | null; feedback: string | null
  source: { kind: string; title: string; url: string; discussion: string }
  verdict: Verdict | null; report: ReportT | null; plan: PlanT | null; error: string | null
}
export interface Summary {
  inbox: number; deep: number; archive: number; deep_running: number; deep_done: number; deep_failed: number; deep_queued: number
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, { cache: 'no-store', ...init })
  } catch {
    throw new ApiError(0, 'Нет связи с сервером карточек')
  }
  let body: any = null
  try { body = await res.json() } catch { /* не JSON: например, страница nginx при выключенном API */ }
  if (res.status === 401 && body?.login) window.dispatchEvent(new Event('nexus-auth-required'))
  if (!res.ok) throw new ApiError(res.status, body?.error ?? `Ошибка ${res.status}`)
  if (body === null) throw new ApiError(0, 'Сервер карточек вернул не JSON: он не запущен?')
  return body as T
}

export const getSummary = () => call<Summary>('/api/summary')
export const getCards = (stack: Stack) => call<{ stack: Stack; cards: Card[] }>(`/api/cards?stack=${stack}`).then(r => r.cards)
export const cardAction = (id: number, action: CardAction) =>
  call<{ id: number; state: CardState }>(`/api/cards/${id}/action`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }),
  })
