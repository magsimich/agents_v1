import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type {
  ActivityEvent, Agent, AppNotification, AppState, EventType, LiveStatus, LogLevel, Priority, Settings, Task,
} from '../types'
import { defaultSettings, makeInitialState } from '../data/seed'
import { hash, rng, uid } from '../lib/utils'
import { groupOf } from '../lib/pipeline'

const KEY = 'nexus.v1'
const LIVE_URL = `${import.meta.env.BASE_URL}status.json`

/* ───────────── персистентность (LocalStorage; замените на API) ───────────── */
function load(): AppState {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) {
      const s = JSON.parse(raw) as AppState
      if (s && Array.isArray(s.agents) && Array.isArray(s.tasks)) {
        return dropSkillAgents({ ...s, settings: { ...defaultSettings, ...s.settings }, live: null })
      }
    }
  } catch { /* повреждённые данные — начинаем заново */ }
  return makeInitialState()
}
function save(s: AppState) {
  try { localStorage.setItem(KEY, JSON.stringify({ ...s, live: null })) } catch { /* квота/приватный режим */ }
}

/* ───────────── чистые помощники ───────────── */
const cap = <T,>(a: T[], n: number) => (a.length > n ? a.slice(0, n) : a)

function pushEvent(s: AppState, type: EventType, text: string, agentId?: string,
  notif?: AppNotification['kind']): AppState {
  const ev: ActivityEvent = { id: uid('e'), ts: Date.now(), type, agentId, text }
  let notifications = s.notifications
  if (notif && s.settings.notify[notif]) {
    notifications = cap([{ id: uid('n'), ts: ev.ts, kind: notif, text, read: false }, ...notifications], 60)
  }
  return { ...s, events: cap([ev, ...s.events], 400), notifications }
}

function pushLog(s: AppState, agentId: string, level: LogLevel, msg: string): AppState {
  const cur = s.logs[agentId] ?? []
  const next = [...cur, { id: uid('l'), ts: Date.now(), level, msg }]
  return { ...s, logs: { ...s.logs, [agentId]: next.length > 300 ? next.slice(-300) : next } }
}

const agentName = (s: AppState, id: string) => s.agents.find(a => a.id === id)?.name ?? 'Агент'
const mapAgent = (s: AppState, id: string, f: (a: Agent) => Agent): AppState =>
  ({ ...s, agents: s.agents.map(a => (a.id === id ? f(a) : a)) })

const LOG_MSGS: [LogLevel, string][] = [
  ['INFO', 'Получено новых материалов: 8'], ['DEBUG', 'Запрос к модели: 1 420 токенов'],
  ['INFO', 'Ответ получен, схема валидна'], ['INFO', 'Сохранено в seen.db'], ['DEBUG', 'Кэш: попадание'],
  ['WARN', 'Повторная попытка: пустой ответ'], ['INFO', 'Идея принята, достоверность 0.6'],
  ['DEBUG', 'Профиль загружен из profile.md'], ['INFO', 'Цикл завершён за 4.2 с'],
]
const AUTO_TASKS = ['Плановый цикл обработки', 'Проверка новых материалов', 'Пересчёт оценок', 'Синхронизация с базой']

/* ───────────── симуляция работы агентов (заменяется реальным backend) ───────────── */
function tick(prev: AppState): AppState {
  const r = rng(Date.now() & 0xffff)
  let s = prev
  const isLive = (a: Agent) => !!(s.live?.ok && a.real)
  const now = Date.now()

  // 1. запуск задач из очереди
  for (const t of s.tasks.filter(x => x.status === 'pending')) {
    const ag = s.agents.find(a => a.id === t.agentId)
    const busy = s.tasks.some(x => x.status === 'running' && x.agentId === t.agentId)
    if (ag && ag.status === 'running' && !busy && !isLive(ag)) {
      s = { ...s, tasks: s.tasks.map(x => (x.id === t.id ? { ...x, status: 'running', startedAt: now } : x)) }
      s = pushEvent(s, 'task_started', `${ag.name} начал «${t.name}»`, ag.id)
    }
  }

  // 2. прогресс выполняющихся задач
  for (const t of s.tasks.filter(x => x.status === 'running')) {
    const ag = s.agents.find(a => a.id === t.agentId)
    if (!ag || ag.status !== 'running' || isLive(ag)) continue
    const progress = Math.min(100, t.progress + Math.round(5 + r() * 14))
    if (progress >= 100) {
      if (r() < 0.06) {
        s = { ...s, tasks: s.tasks.map(x => (x.id === t.id ? { ...x, status: 'failed', progress: 92, finishedAt: now, error: 'Таймаут ответа модели' } : x)) }
        s = pushLog(s, ag.id, 'ERROR', `Задача «${t.name}» не завершена: таймаут`)
        s = pushEvent(s, 'task_failed', `Ошибка в задаче «${t.name}»`, ag.id, 'agent_error')
      } else {
        s = { ...s, tasks: s.tasks.map(x => (x.id === t.id ? { ...x, status: 'completed', progress: 100, finishedAt: now } : x)) }
        s = mapAgent(s, ag.id, a => ({ ...a, tasksCompleted: a.tasksCompleted + 1, tokens: a.tokens + Math.round(800 + r() * 2400), lastActive: now }))
        s = pushLog(s, ag.id, 'INFO', `Задача «${t.name}» завершена`)
        s = pushEvent(s, 'task_completed', `${ag.name} завершил «${t.name}»`, ag.id, 'task_completed')
      }
    } else {
      s = { ...s, tasks: s.tasks.map(x => (x.id === t.id ? { ...x, progress } : x)) }
    }
  }

  // 3. работающие агенты: логи, нагрузка, плановые задачи
  for (const ag of s.agents.filter(a => a.status === 'running' && !isLive(a))) {
    if (r() < 0.7) {
      const [lvl, msg] = LOG_MSGS[Math.floor(r() * LOG_MSGS.length)]
      s = pushLog(s, ag.id, lvl, msg)
    }
    s = mapAgent(s, ag.id, a => ({
      ...a, cpu: Math.max(8, Math.min(92, Math.round(a.cpu + (r() - 0.5) * 16))), lastActive: now,
    }))
    const hasWork = s.tasks.some(x => x.agentId === ag.id && (x.status === 'running' || x.status === 'pending'))
    if (!hasWork && r() < 0.18) {
      const task: Task = {
        id: `t-${Math.floor(2000 + r() * 90000)}`, name: AUTO_TASKS[Math.floor(r() * AUTO_TASKS.length)], agentId: ag.id,
        description: 'Автоматически созданная задача цикла.', status: 'pending', priority: 'low', createdAt: now, progress: 0,
      }
      s = { ...s, tasks: cap([task, ...s.tasks], 200) }
    }
  }
  return s
}

/* ───────────── скиллы пользователя как агенты на сцене ───────────── */
const isSkill = (a: Agent) => !!a.real?.startsWith('skill:')
const dropSkillAgents = (s: AppState): AppState => (s.agents.some(isSkill) ? { ...s, agents: s.agents.filter(a => !isSkill(a)) } : s)
const SKILL_HUES: Agent['hue'][] = ['rose', 'cyan', 'amber', 'emerald', 'violet', 'blue']

function skillToAgent(sk: any, prev?: Agent): Agent {
  const now = Date.now()
  const trigger = sk.trigger === 'interval' ? 'по расписанию' : sk.trigger === 'after_report' ? 'после отчёта' : 'вручную'
  const base: Agent = prev ?? {
    id: `s-${sk.name}`, name: '', description: '', model: 'скилл', status: 'idle', icon: 'sparkles',
    hue: SKILL_HUES[hash(String(sk.name)) % SKILL_HUES.length], cpu: 0, mem: 0, tasksCompleted: 0, tokens: 0, successRate: 100, avgMs: 0,
    lastActive: now, createdAt: now, systemPrompt: '', temperature: 0.2, maxTokens: 0, tools: [], memory: 'none', autonomy: 'autonomous', instructions: '',
  }
  return {
    ...base, id: `s-${sk.name}`, real: `skill:${sk.name}`, name: String(sk.title ?? sk.name), description: `Скилл · ${trigger}`, live: true,
    status: sk.running ? 'running' : sk.enabled ? 'idle' : 'offline', tasksCompleted: sk.runs ?? 0, backlog: sk.queued ?? 0,
    lastActive: sk.last_age_sec != null ? now - sk.last_age_sec * 1000 : base.lastActive, skillAfter: sk.after || '',
  }
}

/* ───────────── реальные данные: status.json из export_status.py ───────────── */
function applyLive(prev: AppState, raw: any): AppState {
  if (!raw || !raw.live || !Array.isArray(raw.agents)) return dropSkillAgents({ ...prev, live: null })
  const now = Date.now()
  // снимок старше минуты — экспортёр не запущен, это не «живые» данные
  const gen = Date.parse(raw.generated_at)
  if (Number.isFinite(gen) && now - gen > 60_000) return dropSkillAgents({ ...prev, live: null, agents: prev.agents.map(a => (a.live ? { ...a, live: false } : a)) })
  const live: LiveStatus = {
    ok: true, at: now, alive: raw.agent_alive, heartbeatAge: raw.heartbeat_age_sec ?? null, counts: raw.counts ?? {}, feedback: raw.feedback ?? {}, itemsTotal: raw.items_total ?? 0,
    recent: raw.recent ?? [], sources: raw.sources ?? [],
  }
  const key2id: Record<string, string> = {}
  prev.agents.forEach(a => { if (a.real) key2id[a.real] = a.id })
  let s: AppState = prev
  const sum = (o: Record<string, number>) => Object.values(o).reduce((x, y) => x + y, 0)
  if (prev.live?.ok) {
    const dIdeas = sum(live.counts) - sum(prev.live.counts)
    if (dIdeas > 0) s = pushEvent(s, 'task_completed', `Агент 1 нашёл новых идей: ${dIdeas}`, key2id.analyst)
    const dRep = (live.counts.reported ?? 0) - (prev.live.counts.reported ?? 0)
    if (dRep > 0) s = pushEvent(s, 'task_completed', `Отправлено отчётов в Telegram: ${dRep}`, key2id.courier, 'task_completed')
  }
  const agents = s.agents.map(a => {
    const src = a.real ? raw.agents.find((x: any) => x.key === a.real) : null
    if (!src) return a
    const next: Agent = { ...a, live: true, tasksCompleted: src.done ?? a.tasksCompleted, backlog: src.backlog ?? 0 }
    if (src.last_age_sec != null) next.lastActive = now - src.last_age_sec * 1000
    if (a.status !== 'paused') next.status = src.active ? 'running' : a.real === 'courier' ? 'online' : 'idle'
    return next
  })
  // скиллы: добавляем новые, обновляем известные, убираем удалённые
  const known = new Map(agents.filter(isSkill).map(a => [a.real!, a]))
  const skillAgents = (Array.isArray(raw.skills) ? raw.skills : []).map((sk: any) => skillToAgent(sk, known.get(`skill:${sk.name}`)))
  return { ...s, agents: [...agents.filter(a => !isSkill(a)), ...skillAgents], live }
}

/* ───────────── контекст ───────────── */
export interface NewAgent {
  name: string; description: string; systemPrompt: string; model: string; temperature: number; maxTokens: number
  tools: string[]; memory: Agent['memory']; autonomy: Agent['autonomy']; icon: string; hue: Agent['hue']; instructions: string
}
export interface NewTask {
  name: string; description: string; agentId: string; priority: Priority; deadline?: number; instructions?: string
}

interface Store extends AppState {
  loading: boolean
  startAgent: (id: string) => void
  /** all = остановить и всю цепочку, а не только этого агента */
  stopAgent: (id: string, all?: boolean) => void
  /** Схема связей на сцене. null — вернуть стандартную цепочку. */
  setLinks: (links: { from: string; to: string }[] | null) => void
  /** Поставить агента в точку сцены (доли экрана). orient: l — широкий экран, p — узкий. */
  moveAgent: (orient: 'l' | 'p', id: string, x: number, y: number) => void
  /** Вернуть стандартную расстановку и связи. */
  resetScene: () => void
  createAgent: (a: NewAgent, run?: boolean) => string
  updateAgent: (id: string, patch: Partial<Agent>) => void
  deleteAgent: (id: string) => void
  createTask: (t: NewTask) => string
  retryTask: (id: string) => void
  stopTask: (id: string) => void
  clearLogs: (agentId: string) => void
  markRead: (id: string) => void
  markAllRead: () => void
  clearNotifications: () => void
  updateSettings: (p: Partial<Settings>) => void
  resetData: () => void
}

const Ctx = createContext<Store | null>(null)
export const useStore = () => {
  const c = useContext(Ctx)
  if (!c) throw new Error('useStore вне StoreProvider')
  return c
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppState>(load)
  const [loading, setLoading] = useState(true)
  const stateRef = useRef(state)
  stateRef.current = state

  useEffect(() => { const t = setTimeout(() => setLoading(false), 650); return () => clearTimeout(t) }, [])
  useEffect(() => { const t = setTimeout(() => save(state), 250); return () => clearTimeout(t) }, [state])

  // тема и анимации → классы на <html>
  useEffect(() => {
    const el = document.documentElement
    el.classList.toggle('light', state.settings.theme === 'light')
    el.classList.toggle('dark', state.settings.theme === 'dark')
    el.classList.toggle('no-anim', !state.settings.animations)
    const rgb = { blue: '91 140 255', violet: '139 92 246', cyan: '34 211 238' }[state.settings.accent]
    el.style.setProperty('--accent', rgb)
  }, [state.settings.theme, state.settings.animations, state.settings.accent])

  useEffect(() => { const t = setInterval(() => setState(tick), 3500); return () => clearInterval(t) }, [])

  useEffect(() => {
    let dead = false
    const pull = async () => {
      try {
        const res = await fetch(`${LIVE_URL}?t=${Date.now()}`, { cache: 'no-store' })
        if (!res.ok) throw new Error(String(res.status))
        const raw = await res.json()
        if (!dead) setState(s => applyLive(s, raw))
      } catch {
        if (!dead) setState(s => (s.live ? dropSkillAgents({ ...s, live: null, agents: s.agents.map(a => ({ ...a, live: false })) }) : s))
      }
    }
    pull()
    const t = setInterval(pull, 5000)
    return () => { dead = true; clearInterval(t) }
  }, [])

  const up = useCallback((f: (s: AppState) => AppState) => setState(f), [])

  const api = useMemo<Omit<Store, keyof AppState | 'loading'>>(() => ({
    // Запуск одного агента поднимает всю цепочку, которая нужна ему в работе (см. lib/pipeline.ts)
    startAgent: id => up(s => {
      const main = s.agents.find(x => x.id === id)
      if (!main) return s
      const ids = groupOf(s.agents, id, s.links).filter(i => s.agents.find(x => x.id === i)?.status !== 'running')
      if (!ids.length) return s
      let n = s
      for (const i of ids) {
        n = mapAgent(n, i, x => ({ ...x, status: 'running', lastActive: Date.now() }))
        n = pushLog(n, i, 'INFO', i === id ? 'Агент запущен' : `Запущен вместе с «${main.name}»`)
      }
      const others = ids.filter(i => i !== id)
      const text = others.length
        ? `${main.name} запущен вместе с цепочкой: ещё ${others.length} ${others.length === 1 ? 'агент' : others.length < 5 ? 'агента' : 'агентов'}`
        : `${main.name} запущен`
      return pushEvent(n, 'agent_started', text, id, 'agent_started')
    }),
    stopAgent: (id, all) => up(s => {
      const a = s.agents.find(x => x.id === id)
      if (!a) return s
      const ids = (all ? groupOf(s.agents, id, s.links) : [id]).filter(i => s.agents.find(x => x.id === i)?.status !== 'paused')
      if (!ids.length) return s
      let n = s
      for (const i of ids) {
        n = mapAgent(n, i, x => ({ ...x, status: 'paused', cpu: 0 }))
        n = { ...n, tasks: n.tasks.map(t => (t.agentId === i && t.status === 'running' ? { ...t, status: 'pending' } : t)) }
        n = pushLog(n, i, 'WARN', 'Агент остановлен пользователем')
      }
      return pushEvent(n, 'agent_stopped', ids.length > 1 ? `Цепочка остановлена: ${ids.length} агентов` : `${a.name} остановлен`, id, 'agent_stopped')
    }),
    createAgent: (p, run) => {
      const id = uid('a')
      up(s => {
        const hueIdx = s.agents.length
        const agent: Agent = {
          id, name: p.name.trim() || 'Новый агент', description: p.description, model: p.model, status: run ? 'running' : 'offline',
          icon: p.icon, hue: p.hue ?? (['blue', 'violet', 'cyan', 'emerald', 'amber', 'rose'] as const)[hueIdx % 6],
          cpu: run ? 18 : 0, mem: 140, tasksCompleted: 0, tokens: 0, successRate: 100, avgMs: 0, lastActive: Date.now(),
          createdAt: Date.now(), systemPrompt: p.systemPrompt, temperature: p.temperature, maxTokens: p.maxTokens,
          tools: p.tools, memory: p.memory, autonomy: p.autonomy, instructions: p.instructions,
        }
        let n: AppState = { ...s, agents: [agent, ...s.agents], logs: { ...s.logs, [id]: [] } }
        n = pushEvent(n, 'agent_created', `Создан агент «${agent.name}»`, id)
        if (run) { n = pushLog(n, id, 'INFO', 'Агент создан и запущен'); n = pushEvent(n, 'agent_started', `${agent.name} запущен`, id, 'agent_started') }
        return n
      })
      return id
    },
    moveAgent: (orient, id, x, y) => up(s => ({ ...s, positions: { ...s.positions, [orient]: { ...s.positions?.[orient], [id]: { x, y } } } })),
    resetScene: () => up(s => pushEvent({ ...s, links: null, positions: undefined }, 'system', 'Расстановка и связи на сцене сброшены')),
    setLinks: links => up(s => pushEvent({ ...s, links }, 'system', links ? 'Схема связей между агентами изменена' : 'Схема связей сброшена к стандартной')),
    updateAgent: (id, patch) => up(s => mapAgent(s, id, a => ({ ...a, ...patch }))),
    deleteAgent: id => up(s => {
      const a = s.agents.find(x => x.id === id)
      if (!a) return s
      const logs = { ...s.logs }; delete logs[id]
      const n = { ...s, agents: s.agents.filter(x => x.id !== id), tasks: s.tasks.filter(t => t.agentId !== id), logs,
        links: s.links ? s.links.filter(l => l.from !== id && l.to !== id) : s.links,
        positions: s.positions && Object.fromEntries(Object.entries(s.positions).map(([k, v]) => [k, Object.fromEntries(Object.entries(v ?? {}).filter(([i]) => i !== id))])) }
      return pushEvent(n, 'system', `Агент «${a.name}» удалён`)
    }),
    createTask: p => {
      const id = `t-${Math.floor(3000 + Math.random() * 90000)}`
      up(s => {
        const task: Task = {
          id, name: p.name.trim(), description: p.description, agentId: p.agentId, priority: p.priority,
          createdAt: Date.now(), progress: 0, status: 'pending', deadline: p.deadline, instructions: p.instructions,
        }
        const n = { ...s, tasks: cap([task, ...s.tasks], 200) }
        return pushEvent(n, 'task_started', `Создана задача «${task.name}» для ${agentName(s, p.agentId)}`, p.agentId)
      })
      return id
    },
    retryTask: id => up(s => {
      const t = s.tasks.find(x => x.id === id)
      if (!t) return s
      const n = { ...s, tasks: s.tasks.map(x => (x.id === id ? { ...x, status: 'pending' as const, progress: 0, error: undefined, finishedAt: undefined, startedAt: undefined } : x)) }
      return pushEvent(n, 'task_started', `Повторный запуск «${t.name}»`, t.agentId)
    }),
    stopTask: id => up(s => {
      const t = s.tasks.find(x => x.id === id)
      if (!t || (t.status !== 'running' && t.status !== 'pending')) return s
      const n = { ...s, tasks: s.tasks.map(x => (x.id === id ? { ...x, status: 'failed' as const, finishedAt: Date.now(), error: 'Остановлено пользователем' } : x)) }
      return pushEvent(n, 'task_failed', `Задача «${t.name}» остановлена`, t.agentId)
    }),
    clearLogs: agentId => up(s => ({ ...s, logs: { ...s.logs, [agentId]: [] } })),
    markRead: id => up(s => ({ ...s, notifications: s.notifications.map(n => (n.id === id ? { ...n, read: true } : n)) })),
    markAllRead: () => up(s => ({ ...s, notifications: s.notifications.map(n => ({ ...n, read: true })) })),
    clearNotifications: () => up(s => ({ ...s, notifications: [] })),
    updateSettings: p => up(s => ({ ...s, settings: { ...s.settings, ...p } })),
    resetData: () => { localStorage.removeItem(KEY); setState({ ...makeInitialState(), settings: stateRef.current.settings }) },
  }), [up])

  const value = useMemo(() => ({ ...state, loading, ...api }), [state, loading, api])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
