import type { AgentStatus, Priority, TaskStatus } from '../types'

export const cn = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(' ')

export const uid = (p = 'id') => `${p}_${Math.random().toString(36).slice(2, 9)}${Date.now().toString(36).slice(-3)}`

/** Детерминированный генератор — графики не прыгают при перерисовке. */
export function rng(seed: number) {
  let s = seed >>> 0 || 1
  return () => {
    s ^= s << 13; s >>>= 0
    s ^= s >>> 17
    s ^= s << 5; s >>>= 0
    return (s % 100000) / 100000
  }
}
export const hash = (str: string) => {
  let h = 2166136261
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619) }
  return h >>> 0
}

export const fmtNum = (n: number) =>
  n >= 1e9 ? (n / 1e9).toFixed(1) + 'B' : n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? (n / 1e3).toFixed(1) + 'K' : String(Math.round(n))

export function ago(ts: number, now = Date.now()) {
  const s = Math.max(0, Math.round((now - ts) / 1000))
  if (s < 10) return 'только что'
  if (s < 60) return `${s} с назад`
  const m = Math.round(s / 60)
  if (m < 60) return `${m} мин назад`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} ч назад`
  return `${Math.round(h / 24)} д назад`
}

export function fmtDuration(ms: number) {
  const s = Math.round(ms / 1000)
  if (s < 60) return `${s} с`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} мин ${s % 60} с`
  return `${Math.floor(m / 60)} ч ${m % 60} мин`
}

export const fmtTime = (ts: number) => new Date(ts).toLocaleTimeString('ru-RU', { hour12: false })
export const fmtDateTime = (ts: number) =>
  new Date(ts).toLocaleString('ru-RU', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })

export const startOfDay = (ts: number) => { const d = new Date(ts); d.setHours(0, 0, 0, 0); return d.getTime() }

export const STATUS_LABEL: Record<AgentStatus, string> = {
  running: 'Работает', idle: 'Ожидает', online: 'Онлайн', offline: 'Офлайн', error: 'Ошибка', paused: 'Остановлен',
}
export const TASK_LABEL: Record<TaskStatus, string> = {
  pending: 'В очереди', running: 'Выполняется', completed: 'Готово', failed: 'Ошибка',
}
export const PRIORITY_LABEL: Record<Priority, string> = {
  low: 'Низкий', medium: 'Средний', high: 'Высокий', critical: 'Критичный',
}
export const PRIORITY_RANK: Record<Priority, number> = { low: 0, medium: 1, high: 2, critical: 3 }

export const MODELS = ['claude-sonnet-5-5', 'claude-opus-5-5', 'claude-haiku-5-5', 'claude-fable-5-2', 'g4f / gpt-4o-mini']
export const TOOLS = ['Поиск в вебе', 'HTTP-запросы', 'Чтение файлов', 'SQLite', 'Telegram', 'RSS', 'Python']

export const HUE: Record<string, { text: string; bg: string; ring: string; hex: string }> = {
  blue: { text: 'text-accent', bg: 'bg-accent/15', ring: 'ring-accent/30', hex: '#5b8cff' },
  violet: { text: 'text-violet', bg: 'bg-violet/15', ring: 'ring-violet/30', hex: '#8b5cf6' },
  cyan: { text: 'text-cyan', bg: 'bg-cyan/15', ring: 'ring-cyan/30', hex: '#22d3ee' },
  emerald: { text: 'text-ok', bg: 'bg-ok/15', ring: 'ring-ok/30', hex: '#34d399' },
  amber: { text: 'text-warn', bg: 'bg-warn/15', ring: 'ring-warn/30', hex: '#fbbf24' },
  rose: { text: 'text-bad', bg: 'bg-bad/15', ring: 'ring-bad/30', hex: '#f87171' },
}
