export type AgentStatus = 'running' | 'idle' | 'online' | 'offline' | 'error' | 'paused'
export type TaskStatus = 'pending' | 'running' | 'completed' | 'failed'
export type Priority = 'low' | 'medium' | 'high' | 'critical'
export type LogLevel = 'INFO' | 'WARN' | 'ERROR' | 'DEBUG'
export type Autonomy = 'manual' | 'assisted' | 'autonomous'

export interface Agent {
  id: string
  name: string
  description: string
  model: string
  status: AgentStatus
  icon: string
  hue: 'blue' | 'violet' | 'cyan' | 'emerald' | 'amber' | 'rose'
  cpu: number
  mem: number
  tasksCompleted: number
  tokens: number
  successRate: number
  avgMs: number
  lastActive: number
  createdAt: number
  systemPrompt: string
  temperature: number
  maxTokens: number
  tools: string[]
  memory: 'none' | 'session' | 'persistent'
  autonomy: Autonomy
  instructions: string
  /** Реальный агент пайплайна income-agent: числа приходят из status.json */
  real?: string
  live?: boolean
  /** Для агента-скилла: от какого агента цепочки идёт нить (collector | analyst | fit | researcher | courier) */
  skillAfter?: string
  backlog?: number
}

export interface Task {
  id: string
  name: string
  description: string
  agentId: string
  status: TaskStatus
  priority: Priority
  createdAt: number
  startedAt?: number
  finishedAt?: number
  progress: number
  deadline?: number
  instructions?: string
  error?: string
}

export interface LogLine {
  id: string
  ts: number
  level: LogLevel
  msg: string
}

export type EventType =
  | 'agent_created' | 'agent_started' | 'agent_stopped'
  | 'task_started' | 'task_completed' | 'task_failed' | 'error' | 'system'

export interface ActivityEvent {
  id: string
  ts: number
  type: EventType
  agentId?: string
  text: string
}

export interface AppNotification {
  id: string
  ts: number
  kind: 'task_completed' | 'agent_error' | 'agent_started' | 'agent_stopped'
  text: string
  read: boolean
}

export interface Settings {
  theme: 'dark' | 'light'
  accent: 'blue' | 'violet' | 'cyan'
  animations: boolean
  density: 'comfortable' | 'compact'
  workspaceName: string
  timezone: string
  language: 'ru' | 'en'
  userName: string
  userRole: string
  defaultModel: string
  enabledModels: string[]
  apiKeys: { id: string; name: string; value: string; created: number }[]
  notify: { task_completed: boolean; agent_error: boolean; agent_started: boolean; agent_stopped: boolean }
  members: { id: string; name: string; role: string }[]
  twoFactor: boolean
  sessionTimeout: number
  sidebarCollapsed: boolean
}

export interface LiveStatus {
  ok: boolean
  /** Подаёт ли run.py сигнал «жив» (последний не старше 15 минут). undefined у старого status.json */
  alive?: boolean
  heartbeatAge?: number | null
  at: number
  counts: Record<string, number>
  feedback: Record<string, number>
  itemsTotal: number
  recent: { id: number; niche: string; status: string; credibility: number | null; fit: number | null; source: string }[]
  sources: { source: string; items: number; ideas: number }[]
}

export interface AppState {
  agents: Agent[]
  tasks: Task[]
  logs: Record<string, LogLine[]>
  events: ActivityEvent[]
  notifications: AppNotification[]
  settings: Settings
  live: LiveStatus | null
  /** Схема связей между агентами, которую правил пользователь. null/нет = стандартная цепочка. */
  links?: { from: string; to: string }[] | null
  /** Где пользователь поставил агентов на сцене (доли экрана 0..1), отдельно для широкого (l) и узкого (p) экрана. */
  positions?: Partial<Record<'l' | 'p', Record<string, { x: number; y: number }>>>
}
