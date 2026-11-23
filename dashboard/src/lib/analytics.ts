import type { Agent } from '../types'
import { hash, rng } from './utils'

export type Range = '24H' | '7D' | '30D' | '90D'
export const RANGES: Range[] = ['24H', '7D', '30D', '90D']

export interface Row {
  label: string
  ts: number
  total: number
  tokens: number
  errors: number
  avgMs: number
  success: number
  [agentId: string]: number | string
}

const CFG: Record<Range, { n: number; step: number; per: number }> = {
  '24H': { n: 24, step: 3_600_000, per: 1 / 24 },
  '7D': { n: 7, step: 86_400_000, per: 1 },
  '30D': { n: 30, step: 86_400_000, per: 1 },
  '90D': { n: 30, step: 3 * 86_400_000, per: 3 },
}

/** Демо-ряды: детерминированы по агенту и диапазону. Подключите реальный API вместо этой функции. */
export function buildSeries(agents: Agent[], range: Range): Row[] {
  const { n, step, per } = CFG[range]
  const now = Date.now()
  const rows: Row[] = []
  for (let i = 0; i < n; i++) {
    const ts = now - (n - 1 - i) * step
    const d = new Date(ts)
    const label = range === '24H' ? `${String(d.getHours()).padStart(2, '0')}:00`
      : d.toLocaleDateString('ru-RU', { day: '2-digit', month: 'short' })
    const row: Row = { label, ts, total: 0, tokens: 0, errors: 0, avgMs: 0, success: 0 }
    let ms = 0, ok = 0, k = 0
    for (const a of agents) {
      const r = rng(hash(a.id + range) + i * 7919)
      const daily = Math.max(1, a.tasksCompleted / 30)
      const wave = 0.65 + 0.35 * Math.sin((i / n) * Math.PI * 2 + (hash(a.id) % 7))
      const v = Math.round(daily * per * wave * (0.6 + r() * 0.8) * (a.status === 'offline' ? 0.3 : 1))
      row[a.id] = v
      row.total += v
      row.tokens += Math.round(v * (a.tokens / Math.max(1, a.tasksCompleted)) || v * 60)
      row.errors += r() < 0.18 ? Math.ceil(r() * 3 * Math.max(0.3, per)) : 0
      ms += (a.avgMs || 1500) * (0.8 + r() * 0.4); ok += a.successRate - r() * 4; k++
    }
    row.avgMs = Math.round(ms / Math.max(1, k))
    row.success = Math.round((ok / Math.max(1, k)) * 10) / 10
    rows.push(row)
  }
  return rows
}

export const pct = (rows: Row[], key: keyof Row & string) => {
  const h = Math.floor(rows.length / 2)
  const first = rows.slice(0, h), second = rows.slice(rows.length - h)  // равные половины
  const a = first.reduce((s, r) => s + (r[key] as number), 0) / Math.max(1, first.length)
  const b = second.reduce((s, r) => s + (r[key] as number), 0) / Math.max(1, second.length)
  return a ? Math.round(((b - a) / a) * 1000) / 10 : 0
}
