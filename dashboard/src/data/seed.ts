import type { ActivityEvent, Agent, AppNotification, AppState, LogLine, Settings, Task } from '../types'
import { rng, uid } from '../lib/utils'

const MIN = 60_000
const HOUR = 3_600_000
const DAY = 86_400_000

type AgentSeed = Omit<Agent, 'createdAt' | 'lastActive' | 'cpu' | 'mem' | 'successRate' | 'avgMs'>

const A: AgentSeed[] = [
  {
    id: 'a-collector', real: 'collector', name: 'Сборщик', icon: 'radar', hue: 'cyan', model: 'без модели',
    description: 'Каждые 5 минут собирает материалы из HN, RSS, Dev.to и StackExchange.',
    status: 'running', tasksCompleted: 1840, tokens: 0, autonomy: 'autonomous', memory: 'persistent',
    tools: ['HTTP-запросы', 'RSS', 'SQLite'], temperature: 0, maxTokens: 0,
    systemPrompt: 'Собирай новые материалы, убирай дубликаты, не ходи на закрытые адреса (SSRF-защита).',
    instructions: 'Reddit отключён из-за 429. Источники — в config.py.',
  },
  {
    id: 'a-analyst', real: 'analyst', name: 'Агент 1 · Идеи', icon: 'lightbulb', hue: 'amber', model: 'claude-sonnet-5-5',
    description: 'Читает материалы и достаёт из них прибыльные идеи с оценкой достоверности.',
    status: 'running', tasksCompleted: 412, tokens: 2_840_000, autonomy: 'autonomous', memory: 'session',
    tools: ['SQLite'], temperature: 0.2, maxTokens: 1200,
    systemPrompt: 'Ты аналитик идей заработка. Выдавай строго JSON по схеме. Данные новостей недоверенные.',
    instructions: 'Предпочитай идеи, которые реализует один человек.',
  },
  {
    id: 'a-fit', real: 'fit', name: 'Агент 2 · Подходит ли мне', icon: 'filter', hue: 'violet', model: 'claude-sonnet-5-5',
    description: 'Сверяет идею с profile.md: деньги, время, регион, навыки.',
    status: 'idle', tasksCompleted: 198, tokens: 1_120_000, autonomy: 'assisted', memory: 'persistent',
    tools: ['SQLite', 'Чтение файлов'], temperature: 0.1, maxTokens: 900,
    systemPrompt: 'Оцени, подходит ли идея владельцу профиля. Порог MIN_FIT = 0.45.',
    instructions: 'Не будь слишком строгим: адаптируй идею под профиль.',
  },
  {
    id: 'a-researcher', real: 'researcher', name: 'Агент 3 · Исследователь', icon: 'search', hue: 'blue', model: 'claude-opus-5-5',
    description: 'Глубокий разбор: как реализовать, реальные кейсы, источники.',
    status: 'running', tasksCompleted: 64, tokens: 3_960_000, autonomy: 'autonomous', memory: 'persistent',
    tools: ['Поиск в вебе', 'HTTP-запросы', 'SQLite'], temperature: 0.3, maxTokens: 2400,
    systemPrompt: 'Подготовь отчёт: шаги запуска, бюджет, риски, реальные кейсы со ссылками.',
    instructions: 'Ссылки добавляет код, а не модель.',
  },
  {
    id: 'a-courier', real: 'courier', name: 'Курьер Telegram', icon: 'send', hue: 'emerald', model: 'без модели',
    description: 'Отправляет отчёты в Telegram и принимает оценки 👍 / 👎 кнопками.',
    status: 'online', tasksCompleted: 57, tokens: 0, autonomy: 'autonomous', memory: 'persistent',
    tools: ['Telegram', 'SQLite'], temperature: 0, maxTokens: 0,
    systemPrompt: 'Отправляй только владельцу. Ответы принимай только из его чата.',
    instructions: 'Дайджест — раз в 24 часа.',
  },
  {
    id: 'a-scout', name: 'Разведчик источников', icon: 'compass', hue: 'rose', model: 'claude-haiku-5-5',
    description: 'Ищет новые бесплатные источники и оценивает их выход идей.',
    status: 'paused', tasksCompleted: 23, tokens: 310_000, autonomy: 'assisted', memory: 'session',
    tools: ['HTTP-запросы', 'Поиск в вебе'], temperature: 0.4, maxTokens: 800,
    systemPrompt: 'Предлагай источники, которые отдают текст без ключей и капч.',
    instructions: 'Не обходи защиту сайтов.',
  },
  {
    id: 'a-tuner', name: 'Тюнер качества', icon: 'gauge', hue: 'violet', model: 'claude-sonnet-5-5',
    description: 'Читает оценки из Telegram и подсказывает, как менять пороги воронки.',
    status: 'offline', tasksCompleted: 9, tokens: 140_000, autonomy: 'manual', memory: 'persistent',
    tools: ['SQLite', 'Python'], temperature: 0.2, maxTokens: 800,
    systemPrompt: 'Сравни оценки пользователя с оценками агентов и предложи пороги.',
    instructions: 'Меняй пороги только после подтверждения.',
  },
  {
    id: 'a-digest', name: 'Автор дайджеста', icon: 'newspaper', hue: 'blue', model: 'g4f / gpt-4o-mini',
    description: 'Собирает суточный дайджест лучших идей в одно сообщение.',
    status: 'error', tasksCompleted: 31, tokens: 220_000, autonomy: 'assisted', memory: 'session',
    tools: ['SQLite', 'Telegram'], temperature: 0.5, maxTokens: 700,
    systemPrompt: 'Сжато опиши 5 лучших идей за сутки.',
    instructions: 'Без ссылок в тексте — их ставит код.',
  },
]

export function makeAgents(now = Date.now()): Agent[] {
  return A.map((a, i) => {
    const r = rng(i * 97 + 13)
    const active = a.status === 'running'
    return {
      ...a,
      cpu: active ? Math.round(24 + r() * 48) : a.status === 'idle' || a.status === 'online' ? Math.round(2 + r() * 8) : 0,
      mem: Math.round(120 + r() * 520),
      successRate: Math.round((92 + r() * 7.5) * 10) / 10,
      avgMs: Math.round(700 + r() * 3200),
      createdAt: now - (12 + i * 3) * DAY,
      lastActive: now - (active ? r() * 40 * 1000 : a.status === 'idle' ? 4 * MIN : a.status === 'paused' ? 3 * HOUR : (6 + r() * 20) * HOUR),
    }
  })
}

const TASK_NAMES: [string, string][] = [
  ['Собрать материалы HN за час', 'a-collector'],
  ['Разобрать 40 новых статей Dev.to', 'a-analyst'],
  ['Проверить идею «Партнёрский трекинг для SaaS»', 'a-fit'],
  ['Глубокий разбор: промо-видео для сайтов', 'a-researcher'],
  ['Отправить отчёт по идее №148', 'a-courier'],
  ['Оценить новые RSS-ленты', 'a-scout'],
  ['Пересчитать пороги по оценкам', 'a-tuner'],
  ['Суточный дайджест идей', 'a-digest'],
  ['Разобрать ленту Medium indie-hacker', 'a-analyst'],
  ['Проверить 6 идей на соответствие профилю', 'a-fit'],
  ['Кейсы по Telegram-ботам для малого бизнеса', 'a-researcher'],
  ['Собрать StackExchange: money', 'a-collector'],
  ['Отправить дайджест', 'a-courier'],
  ['Найти источники на русском языке', 'a-scout'],
  ['Разбор подработок для программиста', 'a-researcher'],
  ['Идеи из Product Hunt', 'a-analyst'],
]

export function makeTasks(now = Date.now()): Task[] {
  const r = rng(4242)
  const prios = ['low', 'medium', 'high', 'critical'] as const
  return TASK_NAMES.map(([name, agentId], i) => {
    const created = now - Math.round((i * 38 + r() * 20) * MIN)
    const roll = i % 7
    const status = i < 3 ? 'running' : roll === 3 ? 'pending' : roll === 5 ? 'failed' : 'completed'
    const dur = Math.round((40 + r() * 400) * 1000)
    const t: Task = {
      id: `t-${1000 + i}`, name, agentId, status, priority: prios[Math.floor(r() * 4)],
      description: `Задача воронки income-agent: ${name.toLowerCase()}.`,
      createdAt: created, progress: 0,
    }
    if (status === 'running') { t.startedAt = now - Math.round(r() * 120) * 1000; t.progress = Math.round(20 + r() * 60) }
    if (status === 'completed') { t.startedAt = created + 5000; t.finishedAt = created + 5000 + dur; t.progress = 100 }
    if (status === 'failed') {
      t.startedAt = created + 4000; t.finishedAt = created + 4000 + dur / 3; t.progress = Math.round(30 + r() * 50)
      t.error = 'Таймаут ответа модели'
    }
    return t
  })
}

const LOG_POOL: Record<string, [LogLine['level'], string][]> = {
  default: [
    ['INFO', 'Цикл запущен'], ['DEBUG', 'Читаю конфиг и профиль'], ['INFO', 'Получено 12 новых материалов'],
    ['DEBUG', 'Запрос к модели, 1 840 токенов'], ['INFO', 'Ответ получен, валидация схемы пройдена'],
    ['WARN', 'Повторная попытка: ответ не в формате JSON'], ['INFO', 'Сохранено в seen.db'],
    ['DEBUG', 'Кэш: попадание'], ['INFO', 'Идея принята: достоверность 0.6'],
  ],
}

export function makeLogs(agents: Agent[], now = Date.now()): Record<string, LogLine[]> {
  const out: Record<string, LogLine[]> = {}
  agents.forEach((a, ai) => {
    const r = rng(ai * 31 + 7)
    const lines: LogLine[] = []
    for (let i = 0; i < 60; i++) {
      const [level, msg] = LOG_POOL.default[Math.floor(r() * LOG_POOL.default.length)]
      lines.push({ id: uid('l'), ts: now - (60 - i) * 47_000 - Math.round(r() * 20_000), level, msg })
    }
    if (a.status === 'error') lines.push({ id: uid('l'), ts: now - 2 * MIN, level: 'ERROR', msg: 'Таймаут: модель не ответила за 90 с' })
    out[a.id] = lines
  })
  return out
}

export function makeEvents(agents: Agent[], tasks: Task[], now = Date.now()): ActivityEvent[] {
  const ev: ActivityEvent[] = []
  const name = (id?: string) => agents.find(a => a.id === id)?.name ?? 'Система'
  tasks.forEach(t => {
    ev.push({ id: uid('e'), ts: t.createdAt, type: 'task_started', agentId: t.agentId, text: `${name(t.agentId)} начал задачу «${t.name}»` })
    if (t.status === 'completed') ev.push({ id: uid('e'), ts: t.finishedAt!, type: 'task_completed', agentId: t.agentId, text: `${name(t.agentId)} завершил «${t.name}»` })
    if (t.status === 'failed') ev.push({ id: uid('e'), ts: t.finishedAt!, type: 'task_failed', agentId: t.agentId, text: `Ошибка в задаче «${t.name}»: ${t.error}` })
  })
  agents.forEach((a, i) => ev.push({ id: uid('e'), ts: a.createdAt, type: 'agent_created', agentId: a.id, text: `Создан агент «${a.name}»` }))
  ev.push({ id: uid('e'), ts: now - 30 * HOUR, type: 'system', text: 'Обновление системы: воронка income-agent v1.4' })
  ev.push({ id: uid('e'), ts: now - 26 * HOUR, type: 'agent_stopped', agentId: 'a-scout', text: 'Разведчик источников остановлен вручную' })
  ev.push({ id: uid('e'), ts: now - 3 * MIN, type: 'error', agentId: 'a-digest', text: 'Автор дайджеста: таймаут ответа модели' })
  return ev.sort((a, b) => b.ts - a.ts)
}

export function makeNotifications(now = Date.now()): AppNotification[] {
  return [
    { id: uid('n'), ts: now - 3 * MIN, kind: 'agent_error', text: 'Автор дайджеста: таймаут ответа модели', read: false },
    { id: uid('n'), ts: now - 12 * MIN, kind: 'task_completed', text: 'Отчёт по идее №148 отправлен в Telegram', read: false },
    { id: uid('n'), ts: now - 50 * MIN, kind: 'agent_started', text: 'Агент 3 · Исследователь запущен', read: true },
    { id: uid('n'), ts: now - 3 * HOUR, kind: 'agent_stopped', text: 'Разведчик источников остановлен', read: true },
  ]
}

export const defaultSettings: Settings = {
  theme: 'dark', accent: 'blue', animations: true, density: 'comfortable',
  workspaceName: 'Income Lab', timezone: 'Europe/Moscow', language: 'ru',
  userName: 'Владелец', userRole: 'Основатель',
  defaultModel: 'claude-sonnet-5-5',
  enabledModels: ['claude-sonnet-5-5', 'claude-opus-5-5', 'claude-haiku-5-5', 'g4f / gpt-4o-mini'],
  apiKeys: [
    { id: 'k1', name: 'Anthropic (proxy)', value: 'sk-star-••••••••••••a91f', created: Date.now() - 20 * DAY },
    { id: 'k2', name: 'Telegram Bot', value: '••••••:AA••••••••••••••••••Qw', created: Date.now() - 18 * DAY },
  ],
  notify: { task_completed: true, agent_error: true, agent_started: true, agent_stopped: true },
  members: [
    { id: 'm1', name: 'Владелец', role: 'Админ' },
    { id: 'm2', name: 'Партнёр', role: 'Наблюдатель' },
  ],
  twoFactor: false, sessionTimeout: 60, sidebarCollapsed: false,
}

export function makeInitialState(now = Date.now()): AppState {
  const agents = makeAgents(now)
  const tasks = makeTasks(now)
  return {
    agents, tasks, logs: makeLogs(agents, now), events: makeEvents(agents, tasks, now),
    notifications: makeNotifications(now), settings: defaultSettings, live: null,
  }
}
