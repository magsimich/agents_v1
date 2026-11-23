import { useMemo, useState, type ReactNode } from 'react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, PolarAngleAxis, PolarGrid, Radar, RadarChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { useStore } from '../store/store'
import { AXIS, ChartTooltip, GRID } from '../components/charts'
import { Card, PageHeader, Segmented, Skeleton } from '../components/ui'
import { buildSeries, RANGES, type Range } from '../lib/analytics'
import { fmtNum, HUE } from '../lib/utils'

function Panel({ title, sub, children, className }: { title: string; sub?: string; children: ReactNode; className?: string }) {
  return (
    <Card className={`p-5 ${className ?? ''}`}>
      <h3 className="text-[15px] font-semibold">{title}</h3>
      {sub && <p className="mb-3 text-xs text-muted">{sub}</p>}
      <div className="mt-3 h-60">{children}</div>
    </Card>
  )
}

export default function Analytics() {
  const { agents, loading } = useStore()
  const [range, setRange] = useState<Range>('7D')
  const rows = useMemo(() => buildSeries(agents, range), [agents, range])
  const top = useMemo(() => [...agents].sort((a, b) => b.tasksCompleted - a.tasksCompleted).slice(0, 6), [agents])
  const perf = useMemo(() => agents.map(a => ({ name: a.name.replace(/^Агент \d · /, 'А: ').slice(0, 16), tasks: a.tasksCompleted, success: a.successRate, fill: HUE[a.hue].hex })), [agents])
  const radar = useMemo(() => top.map(a => ({
    name: a.name.replace(/^Агент \d · /, 'А: ').slice(0, 14),
    Задачи: Math.round((a.tasksCompleted / Math.max(...top.map(x => x.tasksCompleted), 1)) * 100),
    Успешность: a.successRate,
    Скорость: Math.round(100 - (a.avgMs / Math.max(...top.map(x => x.avgMs), 1)) * 60),
  })), [top])
  const margin = { left: -16, right: 6, top: 6 }
  const x = <XAxis dataKey="label" {...AXIS} interval="preserveStartEnd" minTickGap={26} />
  const common = (yfmt?: (v: number) => string) => <><CartesianGrid stroke={GRID} vertical={false} />{x}<YAxis {...AXIS} tickFormatter={yfmt} /><Tooltip content={<ChartTooltip />} cursor={{ fill: 'rgb(138 145 165 / .08)' }} /></>

  return (
    <div>
      <PageHeader title="Аналитика" subtitle="Производительность агентов, токены и ошибки."
        actions={<Segmented id="an-range" value={range} onChange={setRange} options={RANGES.map(r => ({ value: r, label: r }))} />} />
      {loading ? <div className="grid gap-4 lg:grid-cols-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-72" />)}</div> : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Производительность агентов" sub="Выполнено задач за всё время">
            <ResponsiveContainer><BarChart data={perf} margin={margin} layout="vertical">
              <CartesianGrid stroke={GRID} horizontal={false} /><XAxis type="number" {...AXIS} /><YAxis type="category" dataKey="name" width={104} {...AXIS} />
              <Tooltip content={<ChartTooltip />} cursor={{ fill: 'rgb(138 145 165 / .08)' }} />
              <Bar dataKey="tasks" name="Задач" radius={[0, 6, 6, 0]} fill="#5b8cff" />
            </BarChart></ResponsiveContainer>
          </Panel>
          <Panel title="Доля успешных задач" sub="Средняя успешность, %">
            <ResponsiveContainer><LineChart data={rows} margin={margin}>{common(v => `${v}%`)}
              <Line type="monotone" dataKey="success" name="Успешность, %" stroke="#34d399" strokeWidth={2.2} dot={false} activeDot={{ r: 4 }} /></LineChart></ResponsiveContainer>
          </Panel>
          <Panel title="Расход токенов" sub="Все модели">
            <ResponsiveContainer><AreaChart data={rows} margin={margin}>
              <defs><linearGradient id="tk" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#8b5cf6" stopOpacity=".5" /><stop offset="1" stopColor="#8b5cf6" stopOpacity="0" /></linearGradient></defs>
              {common(fmtNum)}<Area type="monotone" dataKey="tokens" name="Токенов" stroke="#8b5cf6" strokeWidth={2.2} fill="url(#tk)" /></AreaChart></ResponsiveContainer>
          </Panel>
          <Panel title="Активность по дням" sub="Завершённые задачи">
            <ResponsiveContainer><BarChart data={rows} margin={margin}>{common()}<Bar dataKey="total" name="Задач" radius={[5, 5, 0, 0]} fill="#22d3ee" /></BarChart></ResponsiveContainer>
          </Panel>
          <Panel title="Ошибки" sub="Количество сбоев">
            <ResponsiveContainer><BarChart data={rows} margin={margin}>{common()}<Bar dataKey="errors" name="Ошибок" radius={[5, 5, 0, 0]} fill="#f87171" /></BarChart></ResponsiveContainer>
          </Panel>
          <Panel title="Среднее время выполнения" sub="Секунды на задачу">
            <ResponsiveContainer><LineChart data={rows} margin={margin}>{common(v => `${(v / 1000).toFixed(1)}`)}
              <Line type="monotone" dataKey="avgMs" name="мс" stroke="#fbbf24" strokeWidth={2.2} dot={false} activeDot={{ r: 4 }} /></LineChart></ResponsiveContainer>
          </Panel>
          <Panel className="lg:col-span-2" title="Сравнение агентов" sub="Топ-6 по задачам: объём, успешность, скорость (0–100)">
            <ResponsiveContainer><RadarChart data={[{ m: 'Задачи' }, { m: 'Успешность' }, { m: 'Скорость' }].map(({ m }) => ({ m, ...Object.fromEntries(radar.map(r => [r.name, (r as Record<string, number | string>)[m]])) }))} outerRadius="72%">
              <PolarGrid stroke={GRID} /><PolarAngleAxis dataKey="m" stroke="rgb(138 145 165)" fontSize={12} />
              {radar.map((r, i) => <Radar key={r.name} name={r.name} dataKey={r.name} stroke={Object.values(HUE)[i % 6].hex} fill={Object.values(HUE)[i % 6].hex} fillOpacity={0.12} />)}
              <Legend wrapperStyle={{ fontSize: 12 }} /><Tooltip content={<ChartTooltip />} />
            </RadarChart></ResponsiveContainer>
          </Panel>
        </div>
      )}
    </div>
  )
}
