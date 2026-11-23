import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { motion } from 'framer-motion'
import {
  AlertTriangle, ArrowDownRight, ArrowRight, ArrowUpRight, Bot, CheckCircle2, Clock, Coins, Plus, Play, Square,
  PlusCircle, Radio, Target, Zap, type LucideIcon,
} from 'lucide-react'
import { useStore } from '../store/store'
import AgentCard from '../components/AgentCard'
import { AXIS, ChartTooltip, GRID } from '../components/charts'
import { Button, Card, Segmented, Skeleton, Sparkline } from '../components/ui'
import { buildSeries, pct, RANGES, type Range } from '../lib/analytics'
import { ago, cn, fmtNum, HUE } from '../lib/utils'
import type { EventType } from '../types'

export const EVENT_ICON: Record<EventType, { i: LucideIcon; c: string }> = {
  agent_created: { i: PlusCircle, c: 'text-violet bg-violet/10' },
  agent_started: { i: Play, c: 'text-ok bg-ok/10' },
  agent_stopped: { i: Square, c: 'text-muted bg-line/10' },
  task_started: { i: Zap, c: 'text-accent bg-accent/10' },
  task_completed: { i: CheckCircle2, c: 'text-ok bg-ok/10' },
  task_failed: { i: AlertTriangle, c: 'text-bad bg-bad/10' },
  error: { i: AlertTriangle, c: 'text-bad bg-bad/10' },
  system: { i: Radio, c: 'text-cyan bg-cyan/10' },
}

function Stat({ label, value, hint, delta, icon: I, data, color, i }: {
  label: string; value: string; hint: string; delta: number; icon: LucideIcon; data: number[]; color: string; i: number
}) {
  const up = delta >= 0
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}>
      <Card hover className="p-5">
        <div className="flex items-center justify-between text-muted">
          <span className="text-[13px] font-medium">{label}</span>
          <I size={17} style={{ color }} />
        </div>
        <div className="mt-3 flex items-end justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[28px] font-semibold leading-none tracking-tight tabular-nums">{value}</p>
            <p className="mt-2 truncate text-xs text-muted">{hint}</p>
          </div>
          <Sparkline data={data} color={color} />
        </div>
        <p className={cn('mt-3 inline-flex items-center gap-1 text-xs font-medium', up ? 'text-ok' : 'text-bad')}>
          {up ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />}{Math.abs(delta)}%
          <span className="font-normal text-muted">к прошлому периоду</span>
        </p>
      </Card>
    </motion.div>
  )
}

export default function Overview() {
  const { agents, events, settings, loading, live } = useStore()
  const nav = useNavigate()
  const [range, setRange] = useState<Range>('7D')
  const series = useMemo(() => buildSeries(agents, range), [agents, range])
  const week = useMemo(() => buildSeries(agents, '7D'), [agents])
  const active = agents.filter(a => a.status === 'running').length
  const done = agents.reduce((s, a) => s + a.tasksCompleted, 0)
  const tokens = agents.reduce((s, a) => s + a.tokens, 0)
  const success = agents.length ? Math.round((agents.reduce((s, a) => s + a.successRate, 0) / agents.length) * 10) / 10 : 0
  const withMs = agents.filter(a => a.avgMs)
  const avg = withMs.length ? withMs.reduce((s, a) => s + a.avgMs, 0) / withMs.length : 0
  const date = new Date().toLocaleDateString('ru-RU', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
  const top = agents.slice(0, 6)
  const f = live?.counts ?? {}
  const fb = live?.feedback ?? {}
  const flat = (n: number) => week.map((_, i) => n + (i % 2 ? 0.3 : 0))

  return (
    <div>
      <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm capitalize text-muted">{date}</p>
          <h1 className="mt-1 text-[28px] font-semibold tracking-tight">
            С возвращением, <span className="bg-gradient-to-r from-accent to-violet bg-clip-text text-transparent">{settings.userName}</span>
          </h1>
          <p className="mt-1 text-sm text-muted">Рабочее пространство «{settings.workspaceName}» · {active} из {agents.length} агентов в работе</p>
        </div>
        <Button variant="primary" onClick={() => nav('/agents/new')}><Plus size={16} />Создать агента</Button>
      </div>

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-36" />)}</div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <Stat i={0} label="Всего агентов" value={String(agents.length)} hint={`${agents.filter(a => a.status === 'offline').length} офлайн`} delta={4.2} icon={Bot} color={HUE.blue.hex} data={flat(agents.length)} />
          <Stat i={1} label="Активные агенты" value={String(active)} hint="работают прямо сейчас" delta={12.5} icon={Radio} color={HUE.emerald.hex} data={week.map((r, i) => active + ((i * 7 + r.errors) % 3))} />
          <Stat i={2} label="Выполнено задач" value={fmtNum(done)} hint="за всё время" delta={pct(week, 'total')} icon={CheckCircle2} color={HUE.violet.hex} data={week.map(r => r.total)} />
          <Stat i={3} label="Токены" value={fmtNum(tokens)} hint="потрачено моделями" delta={pct(week, 'tokens')} icon={Coins} color={HUE.cyan.hex} data={week.map(r => r.tokens)} />
          <Stat i={4} label="Успешность" value={`${success}%`} hint="задач без ошибок" delta={pct(week, 'success')} icon={Target} color={HUE.emerald.hex} data={week.map(r => r.success)} />
          <Stat i={5} label="Среднее время ответа" value={`${(avg / 1000).toFixed(1)} с`} hint="по всем агентам" delta={-pct(week, 'avgMs')} icon={Clock} color={HUE.amber.hex} data={week.map(r => r.avgMs)} />
        </div>
      )}

      {live?.ok && (
        <Card className="mt-6 p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-[15px] font-semibold">Воронка income-agent</h2>
              <p className="text-xs text-muted">Живые данные из seen.db · материалов собрано: {fmtNum(live.itemsTotal)}</p>
            </div>
            <span className="flex items-center gap-1.5 rounded-full border border-ok/25 bg-ok/10 px-2.5 py-1 text-xs text-ok"><span className="h-1.5 w-1.5 animate-pulseDot rounded-full bg-ok" />live</span>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {([['Новые идеи', f.new ?? 0], ['Подходят', f.fit_ok ?? 0], ['Не подходят', f.fit_skip ?? 0], ['Отчёт готов', f.report_ready ?? 0], ['Отправлено', f.reported ?? 0], ['Оценки +/−', `${fb.up ?? 0} / ${fb.down ?? 0}`]] as [string, string | number][]).map(([k, v]) => (
              <div key={k} className="rounded-xl bg-raised/70 p-3"><p className="text-xs text-muted">{k}</p><p className="mt-1 text-xl font-semibold tabular-nums">{v}</p></div>
            ))}
          </div>
        </Card>
      )}

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Card className="p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div><h2 className="text-[15px] font-semibold">Активность агентов</h2><p className="text-xs text-muted">Завершённые задачи за выбранный период</p></div>
            <Segmented id="ov-range" value={range} onChange={setRange} options={RANGES.filter(r => r !== '90D').map(r => ({ value: r, label: r }))} />
          </div>
          <div className="h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ left: -18, right: 6, top: 6 }}>
                <defs>
                  <linearGradient id="ovg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#5b8cff" stopOpacity=".45" /><stop offset="1" stopColor="#8b5cf6" stopOpacity="0" /></linearGradient>
                </defs>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" {...AXIS} interval="preserveStartEnd" minTickGap={24} />
                <YAxis {...AXIS} />
                <Tooltip content={<ChartTooltip />} cursor={{ stroke: 'rgb(138 145 165 / .3)' }} />
                <Area type="monotone" dataKey="total" name="Задач" stroke="#7c83ff" strokeWidth={2.2} fill="url(#ovg)" activeDot={{ r: 4 }} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="flex flex-col p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-[15px] font-semibold">Последние события</h2>
            <button onClick={() => nav('/activity')} className="flex items-center gap-1 text-xs text-muted hover:text-fg">Все<ArrowRight size={13} /></button>
          </div>
          <ul className="-mx-2 flex-1 space-y-0.5">
            {events.slice(0, 8).map(e => {
              const I = EVENT_ICON[e.type]
              return (
                <li key={e.id} className="flex items-start gap-3 rounded-lg px-2 py-2 hover:bg-line/5">
                  <span className={cn('mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg', I.c)}><I.i size={14} /></span>
                  <span className="min-w-0 flex-1"><span className="block text-[13px] leading-snug">{e.text}</span><span className="text-[11px] text-muted">{ago(e.ts)}</span></span>
                </li>
              )
            })}
          </ul>
        </Card>
      </div>

      <div className="mb-3 mt-8 flex items-center justify-between">
        <h2 className="text-[15px] font-semibold">Агенты</h2>
        <button onClick={() => nav('/agents')} className="flex items-center gap-1 text-sm text-muted hover:text-fg">Все агенты<ArrowRight size={14} /></button>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {loading ? Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-64" />) : top.map((a, i) => <AgentCard key={a.id} agent={a} index={i} />)}
      </div>
    </div>
  )
}
