import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Activity, BarChart3, Bell, Bot, CheckCheck, ChevronDown, ChevronsLeft, ChevronsRight, CircleAlert, ListChecks,
  LayoutGrid, Menu, Play, Plus, Search, Settings as Gear, Square, Trash2, Users, Waves, X, Zap,
} from 'lucide-react'
import { useStore } from '../../store/store'
import { AgentIcon, Button, Field, Modal } from '../ui'
import { ago, cn, PRIORITY_LABEL } from '../../lib/utils'
import type { AppNotification, Priority } from '../../types'

/* ───────── глобальные действия интерфейса ───────── */
interface UI { openTask: (agentId?: string) => void }
const UICtx = createContext<UI>({ openTask: () => {} })
export const useUI = () => useContext(UICtx)

const NOTIF_ICON: Record<AppNotification['kind'], { i: typeof Bell; c: string }> = {
  task_completed: { i: CheckCheck, c: 'text-ok bg-ok/10' },
  agent_error: { i: CircleAlert, c: 'text-bad bg-bad/10' },
  agent_started: { i: Play, c: 'text-accent bg-accent/10' },
  agent_stopped: { i: Square, c: 'text-muted bg-line/10' },
}

/* ───────── логотип ───────── */
export function Logo({ small }: { small?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="grid h-8 w-8 place-items-center rounded-[10px] bg-gradient-to-br from-accent to-violet shadow-glow">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M6 19V5l12 14V5" /></svg>
      </span>
      {!small && <span className="text-[17px] font-semibold tracking-[0.14em]">NEXUS</span>}
    </div>
  )
}

/* ───────── боковая панель ───────── */
function Sidebar({ mobile, onNavigate }: { mobile?: boolean; onNavigate?: () => void }) {
  const { agents, tasks, settings, updateSettings, live } = useStore()
  const loc = useLocation()
  const collapsed = settings.sidebarCollapsed && !mobile
  const [open, setOpen] = useState(true)
  const running = agents.filter(a => a.status === 'running').length
  const paused = agents.filter(a => a.status === 'paused').length
  const agentsActive = loc.pathname.startsWith('/agents')
  const item = (isActive: boolean) =>
    cn('group relative flex items-center gap-3 rounded-[10px] px-3 py-2 text-sm font-medium transition',
      isActive ? 'bg-gradient-to-r from-accent/20 to-violet/10 text-fg ring-1 ring-accent/25' : 'text-muted hover:bg-line/5 hover:text-fg',
      collapsed && 'justify-center px-0')
  const Link = ({ to, icon: I, label, end, badge }: { to: string; icon: typeof Bot; label: string; end?: boolean; badge?: number }) => (
    <NavLink to={to} end={end} onClick={onNavigate} title={collapsed ? label : undefined} className={({ isActive }) => item(isActive)}>
      <I size={18} strokeWidth={1.9} className="shrink-0" />
      {!collapsed && <span className="flex-1 truncate">{label}</span>}
      {!collapsed && badge != null && badge > 0 && <span className="rounded-md bg-line/10 px-1.5 text-[11px] text-muted">{badge}</span>}
    </NavLink>
  )
  const sub = (to: string, label: string, n: number) => {
    const active = loc.pathname + loc.search === to || (to === '/agents' && loc.pathname === '/agents' && !loc.search)
    return (
      <NavLink key={to} to={to} onClick={onNavigate}
        className={cn('flex items-center justify-between rounded-lg py-1.5 pl-9 pr-3 text-[13px] transition', active ? 'text-fg' : 'text-muted hover:text-fg')}>
        <span className="flex items-center gap-2"><span className={cn('h-1 w-1 rounded-full', active ? 'bg-accent' : 'bg-line/30')} />{label}</span>
        <span className="text-[11px] opacity-70">{n}</span>
      </NavLink>
    )
  }
  return (
    <aside className={cn('flex h-full flex-col border-r bg-panel/90 backdrop-blur', mobile ? 'w-72' : collapsed ? 'w-[68px]' : 'w-64', 'transition-[width] duration-200')}>
      <div className={cn('flex h-16 items-center border-b px-4', collapsed && 'justify-center px-0')}><Logo small={collapsed} /></div>
      <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Основная навигация">
        <Link to="/" end icon={Waves} label="Океан агентов" />
        <Link to="/overview" icon={LayoutGrid} label="Обзор" />
        <div>
          <div className="flex items-center">
            <div className="flex-1"><Link to="/agents" icon={Bot} label="Агенты" badge={agents.length} /></div>
            {!collapsed && (
              <button aria-label="Раскрыть список агентов" onClick={() => setOpen(o => !o)} className="ml-1 rounded-md p-1.5 text-muted hover:bg-line/5">
                <ChevronDown size={15} className={cn('transition', !open && '-rotate-90')} />
              </button>
            )}
          </div>
          <AnimatePresence initial={false}>
            {!collapsed && open && agentsActive && (
              <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                {sub('/agents', 'Все агенты', agents.length)}
                {sub('/agents?filter=running', 'Работают', running)}
                {sub('/agents?filter=paused', 'Остановлены', paused)}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        <Link to="/tasks" icon={ListChecks} label="Задачи" badge={tasks.filter(t => t.status === 'running' || t.status === 'pending').length} />
        <Link to="/activity" icon={Activity} label="Активность" />
        <Link to="/analytics" icon={BarChart3} label="Аналитика" />
        <Link to="/workspace" icon={Users} label="Рабочее место" />
        <Link to="/settings" icon={Gear} label="Настройки" />
      </nav>
      <div className="space-y-2 border-t p-3">
        {!collapsed && (
          <div className="rounded-xl border bg-raised/60 p-3">
            <div className="flex items-center gap-2 text-xs font-medium">
              <span className={cn('h-2 w-2 rounded-full', live?.ok ? 'bg-ok animate-pulseDot' : 'bg-warn')} />
              {live?.ok ? 'Живые данные' : 'Демо-режим'}
            </div>
            <p className="mt-1 text-xs leading-relaxed text-muted">
              {live?.ok ? `Читаю seen.db: ${Object.values(live.counts).reduce((a, b) => a + b, 0)} идей` : 'Запустите export_status.py, чтобы подключить income-agent'}
            </p>
          </div>
        )}
        {!mobile && (
          <button onClick={() => updateSettings({ sidebarCollapsed: !settings.sidebarCollapsed })} aria-label={collapsed ? 'Развернуть панель' : 'Свернуть панель'}
            className={cn('flex w-full items-center gap-3 rounded-[10px] px-3 py-2 text-sm text-muted transition hover:bg-line/5 hover:text-fg', collapsed && 'justify-center px-0')}>
            {collapsed ? <ChevronsRight size={18} /> : <><ChevronsLeft size={18} />Свернуть</>}
          </button>
        )}
      </div>
    </aside>
  )
}

/* ───────── глобальный поиск ───────── */
function GlobalSearch() {
  const { agents, tasks } = useStore()
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const ql = q.trim().toLowerCase()
  const hitA = useMemo(() => (ql ? agents.filter(a => (a.name + a.description + a.model).toLowerCase().includes(ql)).slice(0, 5) : []), [agents, ql])
  const hitT = useMemo(() => (ql ? tasks.filter(t => (t.name + t.description).toLowerCase().includes(ql)).slice(0, 5) : []), [tasks, ql])
  useEffect(() => {
    const h = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const k = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); (box.current?.querySelector('input') as HTMLInputElement)?.focus() } }
    document.addEventListener('mousedown', h); window.addEventListener('keydown', k)
    return () => { document.removeEventListener('mousedown', h); window.removeEventListener('keydown', k) }
  }, [])
  const go = (to: string) => { nav(to); setOpen(false); setQ('') }
  return (
    <div ref={box} className="relative w-full max-w-md">
      <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
      <input className="field pl-9 pr-14" placeholder="Поиск агентов и задач…" aria-label="Глобальный поиск" value={q}
        onChange={e => { setQ(e.target.value); setOpen(true) }} onFocus={() => setOpen(true)}
        onKeyDown={e => { if (e.key === 'Enter' && hitA[0]) go(`/agents/${hitA[0].id}`); else if (e.key === 'Enter' && hitT[0]) go(`/tasks?q=${encodeURIComponent(q)}`); if (e.key === 'Escape') setOpen(false) }} />
      <kbd className="pointer-events-none absolute right-2.5 top-1/2 hidden -translate-y-1/2 rounded-md border px-1.5 py-0.5 text-[10px] text-muted sm:block">Ctrl K</kbd>
      <AnimatePresence>
        {open && ql && (
          <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="absolute left-0 right-0 top-full z-40 mt-2 max-h-96 overflow-y-auto rounded-xl border bg-panel p-2 shadow-2xl">
            {!hitA.length && !hitT.length && <p className="px-3 py-6 text-center text-sm text-muted">Ничего не найдено по «{q}»</p>}
            {hitA.length > 0 && <p className="px-3 pb-1 pt-2 text-[11px] font-medium uppercase tracking-wider text-muted">Агенты</p>}
            {hitA.map(a => (
              <button key={a.id} onClick={() => go(`/agents/${a.id}`)} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left hover:bg-line/5">
                <AgentIcon agent={a} size={30} /><span className="min-w-0"><span className="block truncate text-sm font-medium">{a.name}</span><span className="block truncate text-xs text-muted">{a.model}</span></span>
              </button>
            ))}
            {hitT.length > 0 && <p className="px-3 pb-1 pt-2 text-[11px] font-medium uppercase tracking-wider text-muted">Задачи</p>}
            {hitT.map(t => (
              <button key={t.id} onClick={() => go(`/tasks?q=${encodeURIComponent(t.name)}`)} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left hover:bg-line/5">
                <span className="grid h-[30px] w-[30px] place-items-center rounded-lg bg-line/5 text-muted"><ListChecks size={15} /></span>
                <span className="min-w-0"><span className="block truncate text-sm">{t.name}</span><span className="block text-xs text-muted">{t.id}</span></span>
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

/* ───────── уведомления ───────── */
function Notifications() {
  const { notifications, markRead, markAllRead, clearNotifications } = useStore()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const unread = notifications.filter(n => !n.read).length
  useEffect(() => {
    const h = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [])
  return (
    <div ref={ref} className="relative">
      <Button variant="secondary" size="icon" onClick={() => setOpen(o => !o)} aria-label="Уведомления" aria-expanded={open} className="relative">
        <Bell size={17} />
        {unread > 0 && <span className="absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-gradient-to-br from-accent to-violet px-1 text-[10px] font-semibold text-white">{unread}</span>}
      </Button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -6, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4 }}
            className="fixed inset-x-3 top-[68px] z-40 overflow-hidden rounded-2xl border bg-panel shadow-2xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:mt-2 sm:w-[380px]">
            <div className="flex items-center justify-between border-b px-4 py-3">
              <p className="text-sm font-semibold">Уведомления {unread > 0 && <span className="ml-1 text-xs font-normal text-muted">{unread} новых</span>}</p>
              <div className="flex gap-1">
                <Button size="sm" variant="ghost" onClick={markAllRead} disabled={!unread}><CheckCheck size={14} />Прочитано</Button>
                <Button size="sm" variant="ghost" onClick={clearNotifications} disabled={!notifications.length} aria-label="Очистить"><Trash2 size={14} /></Button>
              </div>
            </div>
            <div className="max-h-[420px] overflow-y-auto">
              {!notifications.length && <p className="px-4 py-10 text-center text-sm text-muted">Пока ничего нового</p>}
              {notifications.map(n => {
                const I = NOTIF_ICON[n.kind]
                return (
                  <button key={n.id} onClick={() => markRead(n.id)} className={cn('flex w-full gap-3 border-b px-4 py-3 text-left transition last:border-0 hover:bg-line/5', !n.read && 'bg-accent/[.04]')}>
                    <span className={cn('grid h-8 w-8 shrink-0 place-items-center rounded-lg', I.c)}><I.i size={15} /></span>
                    <span className="min-w-0 flex-1"><span className="block text-sm leading-snug">{n.text}</span><span className="mt-0.5 block text-xs text-muted">{ago(n.ts)}</span></span>
                    {!n.read && <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-accent" aria-label="не прочитано" />}
                  </button>
                )
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

/* ───────── создание задачи ───────── */
function TaskModal({ open, onClose, agentId }: { open: boolean; onClose: () => void; agentId?: string }) {
  const { agents, createTask } = useStore()
  const [f, setF] = useState({ name: '', description: '', agentId: '', priority: 'medium' as Priority, deadline: '', instructions: '' })
  const [err, setErr] = useState('')
  useEffect(() => {
    if (open) { setF({ name: '', description: '', agentId: agentId ?? agents[0]?.id ?? '', priority: 'medium', deadline: '', instructions: '' }); setErr('') }
  }, [open, agentId]) // eslint-disable-line react-hooks/exhaustive-deps
  const submit = () => {
    if (!f.name.trim()) return setErr('Введите название задачи')
    if (!f.agentId) return setErr('Выберите агента')
    createTask({ name: f.name, description: f.description, agentId: f.agentId, priority: f.priority, deadline: f.deadline ? new Date(f.deadline).getTime() : undefined, instructions: f.instructions })
    onClose()
  }
  return (
    <Modal open={open} onClose={onClose} title="Новая задача" subtitle="Задача сразу появится в списке задач."
      footer={<><Button variant="ghost" onClick={onClose}>Отмена</Button><Button variant="primary" onClick={submit}><Plus size={15} />Создать задачу</Button></>}>
      <div className="space-y-4">
        <Field label="Название"><input className="field" autoFocus value={f.name} onChange={e => setF({ ...f, name: e.target.value })} placeholder="Например: разобрать новые идеи с HN" /></Field>
        <Field label="Описание"><textarea className="field min-h-20" value={f.description} onChange={e => setF({ ...f, description: e.target.value })} /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Агент"><select className="field" value={f.agentId} onChange={e => setF({ ...f, agentId: e.target.value })}>{agents.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
          <Field label="Приоритет"><select className="field" value={f.priority} onChange={e => setF({ ...f, priority: e.target.value as Priority })}>
            {(['low', 'medium', 'high', 'critical'] as Priority[]).map(p => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}</select></Field>
        </div>
        <Field label="Дедлайн"><input type="datetime-local" className="field" value={f.deadline} onChange={e => setF({ ...f, deadline: e.target.value })} /></Field>
        <Field label="Дополнительные инструкции"><textarea className="field min-h-20" value={f.instructions} onChange={e => setF({ ...f, instructions: e.target.value })} /></Field>
        {err && <p role="alert" className="text-sm text-bad">{err}</p>}
      </div>
    </Modal>
  )
}

/* ───────── каркас ───────── */
export default function AppLayout() {
  const { settings } = useStore()
  const nav = useNavigate()
  const loc = useLocation()
  const [drawer, setDrawer] = useState(false)
  const [task, setTask] = useState<{ open: boolean; agentId?: string }>({ open: false })
  const ui = useMemo<UI>(() => ({ openTask: agentId => setTask({ open: true, agentId }) }), [])
  useEffect(() => { setDrawer(false) }, [loc.pathname])
  return (
    <UICtx.Provider value={ui}>
      <div className="flex h-full bg-bg bg-aurora">
        <div className="hidden lg:block"><Sidebar /></div>
        <AnimatePresence>
          {drawer && (
            <motion.div className="fixed inset-0 z-50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <div className="absolute inset-0 bg-black/60" onClick={() => setDrawer(false)} />
              <motion.div className="absolute inset-y-0 left-0" initial={{ x: -288 }} animate={{ x: 0 }} exit={{ x: -288 }} transition={{ type: 'tween', duration: 0.2 }}>
                <Sidebar mobile onNavigate={() => setDrawer(false)} />
                <button onClick={() => setDrawer(false)} aria-label="Закрыть меню" className="absolute right-[-44px] top-3 rounded-lg bg-panel p-2 text-muted"><X size={18} /></button>
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-16 shrink-0 items-center gap-3 border-b bg-bg/70 px-4 backdrop-blur sm:px-6">
            <Button variant="secondary" size="icon" className="lg:hidden" onClick={() => setDrawer(true)} aria-label="Меню"><Menu size={18} /></Button>
            <Button variant="secondary" size="icon" onClick={() => nav('/')} aria-label="К океану агентов" title="К океану агентов"><Waves size={18} /></Button>
            <GlobalSearch />
            <div className="ml-auto flex items-center gap-2">
              <Button variant="secondary" className="hidden md:inline-flex" onClick={() => ui.openTask()}><Zap size={15} />Задача</Button>
              <Button variant="primary" onClick={() => nav('/agents/new')}><Plus size={16} /><span className="hidden sm:inline">Создать агента</span></Button>
              <Notifications />
              <button onClick={() => nav('/settings')} aria-label="Профиль" className="ml-1 flex items-center gap-2.5 rounded-xl p-1 pr-2 hover:bg-line/5">
                <span className="grid h-8 w-8 place-items-center rounded-full bg-gradient-to-br from-violet to-cyan text-[13px] font-semibold text-white">{settings.userName.slice(0, 1).toUpperCase()}</span>
                <span className="hidden text-left leading-tight xl:block"><span className="block text-[13px] font-medium">{settings.userName}</span><span className="block text-[11px] text-muted">{settings.userRole}</span></span>
              </button>
            </div>
          </header>
          <main className="min-h-0 flex-1 overflow-y-auto">
            <div className={cn('mx-auto w-full max-w-[1500px] px-4 py-6 sm:px-6', settings.density === 'compact' && 'py-4')}>
              <Outlet />
            </div>
          </main>
        </div>
      </div>
      <TaskModal open={task.open} agentId={task.agentId} onClose={() => setTask({ open: false })} />
    </UICtx.Provider>
  )
}
