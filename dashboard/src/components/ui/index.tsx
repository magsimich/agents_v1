import { useEffect, useId, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Bot, Brain, Code2, Compass, Cpu, Database, Filter, Gauge, Globe, Lightbulb, Newspaper, Radar, Rocket,
  Search, Send, Shield, Sparkles, X, Zap, type LucideIcon,
} from 'lucide-react'
import type { Agent, AgentStatus, Priority, TaskStatus } from '../../types'
import { cn, HUE, PRIORITY_LABEL, STATUS_LABEL, TASK_LABEL } from '../../lib/utils'

/* ───────── иконки агентов ───────── */
export const ICONS: Record<string, LucideIcon> = {
  bot: Bot, brain: Brain, code: Code2, compass: Compass, cpu: Cpu, database: Database, filter: Filter, gauge: Gauge,
  globe: Globe, lightbulb: Lightbulb, newspaper: Newspaper, radar: Radar, rocket: Rocket, search: Search, send: Send,
  shield: Shield, sparkles: Sparkles, zap: Zap,
}

export function AgentIcon({ agent, size = 40 }: { agent: Pick<Agent, 'icon' | 'hue'>; size?: number }) {
  const Ico = ICONS[agent.icon] ?? Bot
  const h = HUE[agent.hue]
  return (
    <span className={cn('grid shrink-0 place-items-center rounded-xl ring-1', h.bg, h.text, h.ring)} style={{ width: size, height: size }}>
      <Ico size={size * 0.48} strokeWidth={1.9} />
    </span>
  )
}

/* ───────── кнопки ───────── */
type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'; size?: 'sm' | 'md' | 'icon'
}
export function Button({ variant = 'secondary', size = 'md', className, ...p }: BtnProps) {
  const v = {
    primary: 'bg-gradient-to-b from-accent to-violet text-white shadow-glow hover:brightness-110 border-transparent',
    secondary: 'bg-raised text-fg border-line/10 hover:border-line/25 hover:bg-raised/70',
    ghost: 'bg-transparent text-muted hover:text-fg hover:bg-line/5 border-transparent',
    danger: 'bg-bad/10 text-bad border-bad/25 hover:bg-bad/20',
  }[variant]
  const sz = { sm: 'h-8 px-3 text-[13px] gap-1.5', md: 'h-9 px-3.5 text-sm gap-2', icon: 'h-9 w-9 justify-center' }[size]
  return (
    <button
      {...p}
      className={cn('inline-flex select-none items-center whitespace-nowrap rounded-[10px] border font-medium transition active:scale-[.98] disabled:pointer-events-none disabled:opacity-45', v, sz, className)}
    />
  )
}

/* ───────── карточка ───────── */
export function Card({ className, children, hover, ...p }: { className?: string; children: ReactNode; hover?: boolean } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      {...p}
      className={cn('rounded-2xl border bg-panel/80 shadow-soft backdrop-blur', hover && 'transition duration-200 hover:-translate-y-0.5 hover:border-line/20 hover:shadow-glow', className)}
    >
      {children}
    </div>
  )
}

/* ───────── бейджи ───────── */
const DOT: Record<AgentStatus, string> = {
  running: 'bg-ok', idle: 'bg-warn', online: 'bg-cyan', offline: 'bg-muted', error: 'bg-bad', paused: 'bg-muted',
}
const TXT: Record<AgentStatus, string> = {
  running: 'text-ok bg-ok/10 border-ok/25', idle: 'text-warn bg-warn/10 border-warn/25', online: 'text-cyan bg-cyan/10 border-cyan/25',
  offline: 'text-muted bg-line/5 border-line/10', error: 'text-bad bg-bad/10 border-bad/25', paused: 'text-muted bg-line/5 border-line/10',
}
export function StatusBadge({ status }: { status: AgentStatus }) {
  return (
    <span className={cn('inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium', TXT[status])}>
      <span className={cn('h-1.5 w-1.5 rounded-full', DOT[status], status === 'running' && 'animate-pulseDot')} />
      {STATUS_LABEL[status]}
    </span>
  )
}
const TASK_CLS: Record<TaskStatus, string> = {
  pending: 'text-muted bg-line/5 border-line/10', running: 'text-accent bg-accent/10 border-accent/25',
  completed: 'text-ok bg-ok/10 border-ok/25', failed: 'text-bad bg-bad/10 border-bad/25',
}
export function TaskBadge({ status }: { status: TaskStatus }) {
  return <span className={cn('inline-flex whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium', TASK_CLS[status])}>{TASK_LABEL[status]}</span>
}
const PRIO_CLS: Record<Priority, string> = {
  low: 'text-muted', medium: 'text-cyan', high: 'text-warn', critical: 'text-bad',
}
export function PriorityTag({ p }: { p: Priority }) {
  return (
    <span className={cn('inline-flex items-center gap-1.5 text-xs font-medium', PRIO_CLS[p])}>
      <span className="flex items-end gap-[2px]">
        {[0, 1, 2, 3].map(i => (
          <span key={i} className={cn('w-[3px] rounded-sm', i <= ['low', 'medium', 'high', 'critical'].indexOf(p) ? 'bg-current' : 'bg-line/15')} style={{ height: 4 + i * 2 }} />
        ))}
      </span>
      {PRIORITY_LABEL[p]}
    </span>
  )
}

/* ───────── прогресс, скелетон, спарклайн ───────── */
export function Progress({ value, tone = 'accent', className }: { value: number; tone?: 'accent' | 'ok' | 'bad'; className?: string }) {
  const bar = { accent: 'from-accent to-violet', ok: 'from-ok to-cyan', bad: 'from-bad to-warn' }[tone]
  return (
    <div className={cn('h-1.5 w-full overflow-hidden rounded-full bg-line/10', className)}>
      <motion.div className={cn('h-full rounded-full bg-gradient-to-r', bar)} initial={false} animate={{ width: `${Math.max(0, Math.min(100, value))}%` }} transition={{ duration: 0.6, ease: 'easeOut' }} />
    </div>
  )
}
export const Skeleton = ({ className }: { className?: string }) => <div className={cn('skeleton', className)} />

export function Sparkline({ data, color = '#5b8cff', w = 96, h = 32 }: { data: number[]; color?: string; w?: number; h?: number }) {
  const id = useId()
  if (data.length < 2) return null
  const min = Math.min(...data), max = Math.max(...data), span = max - min || 1
  const pts = data.map((v, i) => [(i / (data.length - 1)) * w, h - 3 - ((v - min) / span) * (h - 6)])
  const d = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(' ')
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="overflow-visible">
      <defs>
        <linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor={color} stopOpacity=".35" /><stop offset="1" stopColor={color} stopOpacity="0" /></linearGradient>
      </defs>
      <path d={`${d} L${w} ${h} L0 ${h} Z`} fill={`url(#${id})`} />
      <path d={d} fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

/* ───────── переключатели ───────── */
export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label?: string }) {
  return (
    <button
      type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
      className={cn('relative h-6 w-11 shrink-0 rounded-full border transition', checked ? 'border-accent/50 bg-accent/80 shadow-glow' : 'border-line/15 bg-line/10')}
    >
      <motion.span className="absolute top-0.5 h-5 w-5 rounded-full bg-white shadow" animate={{ left: checked ? 22 : 2 }} transition={{ type: 'spring', stiffness: 500, damping: 32 }} />
    </button>
  )
}

export function Segmented<T extends string>({ value, onChange, options, id }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; id: string
}) {
  return (
    <div className="inline-flex rounded-[10px] border bg-raised p-0.5">
      {options.map(o => (
        <button key={o.value} type="button" onClick={() => onChange(o.value)}
          className={cn('relative rounded-lg px-3 py-1.5 text-[13px] font-medium transition', value === o.value ? 'text-fg' : 'text-muted hover:text-fg')}>
          {value === o.value && <motion.span layoutId={`seg-${id}`} className="absolute inset-0 rounded-lg bg-line/10 ring-1 ring-line/10" transition={{ type: 'spring', stiffness: 500, damping: 36 }} />}
          <span className="relative flex items-center gap-1.5">{o.label}</span>
        </button>
      ))}
    </div>
  )
}

export function Tabs<T extends string>({ value, onChange, tabs, id }: {
  value: T; onChange: (v: T) => void; tabs: { value: T; label: string; count?: number }[]; id: string
}) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b">
      {tabs.map(t => (
        <button key={t.value} onClick={() => onChange(t.value)}
          className={cn('relative whitespace-nowrap px-3.5 py-2.5 text-sm font-medium transition', value === t.value ? 'text-fg' : 'text-muted hover:text-fg')}>
          {t.label}
          {t.count != null && <span className="ml-1.5 rounded-md bg-line/10 px-1.5 py-0.5 text-[11px] text-muted">{t.count}</span>}
          {value === t.value && <motion.span layoutId={`tab-${id}`} className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-gradient-to-r from-accent to-violet" />}
        </button>
      ))}
    </div>
  )
}

/* ───────── модальное окно ───────── */
export function Modal({ open, onClose, title, subtitle, children, footer, wide }: {
  open: boolean; onClose: () => void; title: string; subtitle?: string; children: ReactNode; footer?: ReactNode; wide?: boolean
}) {
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open, onClose])
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 grid place-items-center p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
          <motion.div role="dialog" aria-modal="true" aria-label={title}
            className={cn('relative flex max-h-[92vh] w-full flex-col rounded-2xl border bg-panel shadow-2xl', wide ? 'max-w-2xl' : 'max-w-lg')}
            initial={{ y: 16, scale: 0.98, opacity: 0 }} animate={{ y: 0, scale: 1, opacity: 1 }} exit={{ y: 10, opacity: 0 }} transition={{ duration: 0.18 }}>
            <div className="flex items-start justify-between gap-4 border-b p-5">
              <div><h3 className="text-base font-semibold">{title}</h3>{subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}</div>
              <button onClick={onClose} aria-label="Закрыть" className="rounded-lg p-1.5 text-muted hover:bg-line/10 hover:text-fg"><X size={18} /></button>
            </div>
            <div className="overflow-y-auto p-5">{children}</div>
            {footer && <div className="flex flex-wrap justify-end gap-2 border-t p-4">{footer}</div>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

/* ───────── заголовок, пустые состояния, поле ───────── */
export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0"><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>{subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}</div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}
export function Empty({ icon: Ico, title, text, action }: { icon: LucideIcon; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="grid place-items-center rounded-2xl border border-dashed px-6 py-14 text-center">
      <span className="mb-3 grid h-11 w-11 place-items-center rounded-xl bg-line/5 text-muted"><Ico size={20} /></span>
      <p className="font-medium">{title}</p>
      {text && <p className="mt-1 max-w-sm text-sm text-muted">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-medium text-fg/90">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  )
}
export function SearchInput({ value, onChange, placeholder, className }: { value: string; onChange: (v: string) => void; placeholder: string; className?: string }) {
  return (
    <div className={cn('relative', className)}>
      <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
      <input className="field pl-9" value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder} />
    </div>
  )
}
