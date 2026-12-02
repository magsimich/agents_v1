import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AlertTriangle, CheckCircle2, Info } from 'lucide-react'
import { AXIS, ChartTooltip, GRID } from '../components/charts'
import { Card, PageHeader, Segmented, Skeleton } from '../components/ui'
import { ApiError } from '../lib/cardsApi'
import { getAnalytics, type Analytics as Data, type SourceRow } from '../lib/analyticsApi'
import { cn, fmtNum } from '../lib/utils'

const PERIODS = [{ value: '7', label: '7 дн' }, { value: '30', label: '30 дн' }, { value: '90', label: '90 дн' }] as const
const pct = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v * 100)}%`)
const margin = { left: -16, right: 6, top: 6 }
const dayLabel = (d: string) => d.slice(5).replace('-', '.')

function Panel({ title, sub, children, className, h = 'h-60' }: { title: string; sub?: string; children: ReactNode; className?: string; h?: string }) {
  return (
    <Card className={cn('p-5', className)}>
      <h3 className="text-[15px] font-semibold">{title}</h3>
      {sub && <p className="text-xs text-muted">{sub}</p>}
      <div className={cn('mt-3', h)}>{children}</div>
    </Card>
  )
}

function Kpi({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <Card className="p-4">
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </Card>
  )
}

function QualityBar({ s }: { s: SourceRow }) {
  if (s.quality == null) return <span className="text-xs text-muted">{s.rated ? `мало оценок (${s.rated})` : 'нет оценок'}</span>
  const good = s.quality >= 0.5
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-24 overflow-hidden rounded bg-line/10"><div className={cn('h-full', good ? 'bg-ok' : s.quality < 0.2 ? 'bg-bad' : 'bg-warn')} style={{ width: `${Math.round(s.quality * 100)}%` }} /></div>
      <span className="text-xs tabular-nums">{pct(s.quality)} <span className="text-muted">({s.positive}/{s.rated})</span></span>
    </div>
  )
}

const LEVEL = {
  good: { i: CheckCircle2, c: 'border-ok/30 bg-ok/[.06] text-ok' },
  warn: { i: AlertTriangle, c: 'border-warn/30 bg-warn/[.06] text-warn' },
  info: { i: Info, c: 'border-accent/30 bg-accent/[.06] text-accent' },
} as const

export default function Analytics() {
  const [days, setDays] = useState('30')
  const [data, setData] = useState<Data | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const load = useCallback(async () => {
    try { setData(await getAnalytics(Number(days))); setErr(null) }
    catch (e) { setErr(e instanceof ApiError ? e.message : 'Ошибка связи') }
  }, [days])
  useEffect(() => { setData(null); load(); const t = setInterval(load, 30_000); return () => clearInterval(t) }, [load])

  const rows = data?.timeline.map(r => ({ ...r, label: dayLabel(r.day) })) ?? []
  const xAxis = <XAxis dataKey="label" {...AXIS} interval="preserveStartEnd" minTickGap={26} />
  const grid = <CartesianGrid stroke={GRID} vertical={false} />
  const tip = <Tooltip content={<ChartTooltip />} cursor={{ fill: 'rgb(138 145 165 / .08)' }} />
  const maxFunnel = Math.max(1, ...(data?.funnel.map(f => f.value) ?? [1]))

  return (
    <div>
      <PageHeader title="Аналитика" subtitle="Настоящие данные из базы агента: что он находит и что из этого полезно вам."
        actions={<Segmented id="an-days" value={days} onChange={setDays} options={PERIODS.map(p => ({ value: p.value, label: p.label }))} />} />

      {err && (
        <Card className="p-6 text-center">
          <p className="font-medium">Нет связи с сервером</p>
          <p className="mt-1 text-sm text-muted">{err}. Запустите <code>python api.py</code> или <code>docker compose up -d</code>.</p>
        </Card>
      )}
      {!err && !data && <div className="grid gap-4 lg:grid-cols-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-64" />)}</div>}

      {data && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Kpi label="Идей найдено" value={data.totals.ideas} />
            <Kpi label="Дошло до отчёта" value={data.totals.reported} />
            <Kpi label="Оценено вами" value={`${data.totals.rated}/${data.totals.reported}`} hint={data.totals.unrated ? `без оценки: ${data.totals.unrated}` : 'все оценены'} />
            <Kpi label="Качество" value={pct(data.totals.quality)} hint={data.totals.quality == null ? 'нужно хотя бы 3 оценки' : `полезных ${data.totals.positive} из ${data.totals.rated}`} />
            <Kpi label="Токенов потрачено" value={fmtNum(data.totals.tokens)} hint={data.usage.some(u => u.estimated) ? 'часть оценочная (g4f)' : undefined} />
          </div>

          {data.insights.length > 0 && (
            <div className="grid gap-2 lg:grid-cols-2">
              {data.insights.map((n, i) => {
                const L = LEVEL[n.level]
                return <div key={i} className={cn('flex items-start gap-2.5 rounded-xl border p-3 text-sm', L.c)}><L.i size={16} className="mt-0.5 shrink-0" /><span className="text-fg">{n.text}</span></div>
              })}
            </div>
          )}

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Воронка" sub="Сколько идей доходит до каждого шага" h="h-auto">
              <div className="space-y-2.5">
                {data.funnel.map(f => (
                  <div key={f.key}>
                    <div className="mb-1 flex justify-between text-xs"><span className="text-muted">{f.label}</span><span className="font-medium tabular-nums">{f.value}</span></div>
                    <div className="h-2 overflow-hidden rounded bg-line/10"><div className="h-full rounded bg-gradient-to-r from-accent to-violet" style={{ width: `${Math.max(f.value ? 2 : 0, (f.value / maxFunnel) * 100)}%` }} /></div>
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title="Идеи и отчёты по дням" sub="Сколько идей нашёл агент 1 и сколько отчётов отправил агент 3">
              <ResponsiveContainer><BarChart data={rows} margin={margin}>{grid}{xAxis}<YAxis {...AXIS} allowDecimals={false} />{tip}
                <Bar dataKey="ideas" name="Идей" radius={[4, 4, 0, 0]} fill="#5b8cff" /><Bar dataKey="reports" name="Отчётов" radius={[4, 4, 0, 0]} fill="#22d3ee" />
                <Legend wrapperStyle={{ fontSize: 12 }} /></BarChart></ResponsiveContainer>
            </Panel>

            <Panel title="Ваши оценки по дням" sub="Полезные (👍, взял в работу) и мимо (👎)">
              <ResponsiveContainer><BarChart data={rows} margin={margin}>{grid}{xAxis}<YAxis {...AXIS} allowDecimals={false} />{tip}
                <Bar dataKey="positive" name="Полезные" stackId="f" fill="#34d399" /><Bar dataKey="negative" name="Мимо" stackId="f" radius={[4, 4, 0, 0]} fill="#f87171" />
                <Legend wrapperStyle={{ fontSize: 12 }} /></BarChart></ResponsiveContainer>
            </Panel>

            <Panel title="Оценка агента 2 против ваших оценок" sub="Если высокая оценка совпадает с вашим 👍, агент 2 подбирает идеи правильно">
              <ResponsiveContainer><BarChart data={data.fit_buckets} margin={margin}>{grid}<XAxis dataKey="label" {...AXIS} /><YAxis {...AXIS} allowDecimals={false} />{tip}
                <Bar dataKey="positive" name="Полезные" stackId="b" fill="#34d399" /><Bar dataKey="negative" name="Мимо" stackId="b" radius={[4, 4, 0, 0]} fill="#f87171" />
                <Legend wrapperStyle={{ fontSize: 12 }} /></BarChart></ResponsiveContainer>
            </Panel>

            <Panel className="lg:col-span-2" title="Источники" sub="Какие источники дают идеи, дошедшие до отчёта, и сколько из них вам оказались полезны" h="h-auto">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead><tr className="border-b text-xs text-muted">{['Источник', 'Материалов', 'Идей', 'Подошли', 'Отчётов', 'Качество'].map(h => <th key={h} className="px-2 py-2 font-medium">{h}</th>)}</tr></thead>
                  <tbody>
                    {data.sources.map(s => (
                      <tr key={s.source} className="border-b last:border-0">
                        <td className="px-2 py-2 font-medium">{s.source}</td><td className="px-2 py-2 tabular-nums">{s.items}</td><td className="px-2 py-2 tabular-nums">{s.ideas}</td>
                        <td className="px-2 py-2 tabular-nums">{s.passed}</td><td className="px-2 py-2 tabular-nums">{s.reported}</td><td className="px-2 py-2"><QualityBar s={s} /></td>
                      </tr>
                    ))}
                    {!data.sources.length && <tr><td colSpan={6} className="px-2 py-6 text-center text-muted">За этот период данных нет</td></tr>}
                  </tbody>
                </table>
              </div>
            </Panel>

            <Panel title="Расход токенов по дням" sub="Все агенты и скиллы вместе">
              <ResponsiveContainer><AreaChart data={rows} margin={margin}>
                <defs><linearGradient id="tk" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#8b5cf6" stopOpacity=".5" /><stop offset="1" stopColor="#8b5cf6" stopOpacity="0" /></linearGradient></defs>
                {grid}{xAxis}<YAxis {...AXIS} tickFormatter={fmtNum} />{tip}<Area type="monotone" dataKey="tokens" name="Токенов" stroke="#8b5cf6" strokeWidth={2.2} fill="url(#tk)" /></AreaChart></ResponsiveContainer>
            </Panel>

            <Panel title="Кто тратит токены" sub="Вход и выход по агентам и скиллам" h="h-auto">
              {!data.usage.length && <p className="py-8 text-center text-sm text-muted">Расходы начнут копиться после ближайших запросов агента.</p>}
              <div className="space-y-2.5">
                {data.usage.map(u => {
                  const total = u.input + u.output
                  return (
                    <div key={u.label}>
                      <div className="mb-1 flex justify-between gap-3 text-xs"><span className="truncate text-muted">{u.name}</span>
                        <span className="shrink-0 font-medium tabular-nums">{u.estimated ? '≈ ' : ''}{fmtNum(total)} · {u.calls} запр.</span></div>
                      <div className="flex h-2 overflow-hidden rounded bg-line/10">
                        <div className="bg-accent" style={{ width: `${(u.input / Math.max(1, data.usage[0].input + data.usage[0].output)) * 100}%` }} />
                        <div className="bg-violet" style={{ width: `${(u.output / Math.max(1, data.usage[0].input + data.usage[0].output)) * 100}%` }} />
                      </div>
                    </div>
                  )
                })}
              </div>
              {data.usage.length > 0 && <p className="mt-3 text-xs text-muted"><span className="mr-1 inline-block h-2 w-2 bg-accent" />вход <span className="mx-1 inline-block h-2 w-2 bg-violet" />выход</p>}
            </Panel>

            <Panel title="Карточки на сайте" sub="Что вы делаете с идеями" h="h-auto">
              <div className="grid grid-cols-2 gap-3 text-sm">
                {[['Новых', data.cards.inbox], ['Смахнули влево (анализ)', data.cards.swiped_left], ['Смахнули вправо (архив)', data.cards.swiped_right], ['Планов готово', data.cards.deep_done]].map(([l, v]) => (
                  <div key={String(l)} className="rounded-lg border bg-raised/60 p-3"><p className="text-xs text-muted">{l}</p><p className="mt-0.5 text-xl font-semibold tabular-nums">{v}</p></div>
                ))}
              </div>
            </Panel>

            <Panel title="Скиллы" sub="Запуски и документы за период" h="h-auto">
              {!data.skills.length && <p className="py-6 text-center text-sm text-muted">Скиллы за этот период не запускались.</p>}
              {data.skills.length > 0 && (
                <table className="w-full text-left text-sm">
                  <thead><tr className="border-b text-xs text-muted">{['Скилл', 'Запусков', 'Удачных', 'Сбоев', 'Документов'].map(h => <th key={h} className="px-2 py-2 font-medium">{h}</th>)}</tr></thead>
                  <tbody>{data.skills.map(s => (
                    <tr key={s.skill} className="border-b last:border-0"><td className="px-2 py-2 font-medium">{s.skill}</td><td className="px-2 py-2 tabular-nums">{s.runs}</td>
                      <td className="px-2 py-2 tabular-nums text-ok">{s.done}</td><td className={cn('px-2 py-2 tabular-nums', s.failed > 0 && 'text-bad')}>{s.failed}</td><td className="px-2 py-2 tabular-nums">{s.docs}</td></tr>
                  ))}</tbody>
                </table>
              )}
            </Panel>
          </div>
          <p className="text-xs text-muted">«Качество» считается по вашим оценкам под отчётами в Telegram: 👍 и «взял в работу» — удача, 👎 и «мимо» — промах, учитывается последнее нажатие. Проценты показываются, когда есть хотя бы 3 оценки.</p>
        </div>
      )}
    </div>
  )
}
