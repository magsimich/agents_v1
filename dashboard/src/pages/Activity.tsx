import { useMemo, useState } from 'react'
import { Activity as Pulse } from 'lucide-react'
import { useStore } from '../store/store'
import { Card, Empty, PageHeader, Segmented } from '../components/ui'
import { EVENT_ICON } from './Overview'
import { cn, fmtTime, startOfDay } from '../lib/utils'
import type { EventType } from '../types'

const GROUPS: Record<string, EventType[]> = {
  all: [], agents: ['agent_created', 'agent_started', 'agent_stopped'],
  tasks: ['task_started', 'task_completed', 'task_failed'], errors: ['error', 'task_failed'], system: ['system'],
}

export default function Activity() {
  const { events, agents } = useStore()
  const [f, setF] = useState('all')
  const [agent, setAgent] = useState('all')
  const sections = useMemo(() => {
    const today = startOfDay(Date.now()), yest = today - 86_400_000
    const list = events.filter(e => (f === 'all' || GROUPS[f].includes(e.type)) && (agent === 'all' || e.agentId === agent))
    return [
      { title: 'Сегодня', items: list.filter(e => e.ts >= today) },
      { title: 'Вчера', items: list.filter(e => e.ts >= yest && e.ts < today) },
      { title: 'Ранее', items: list.filter(e => e.ts < yest) },
    ].filter(s => s.items.length)
  }, [events, f, agent])

  return (
    <div>
      <PageHeader title="Активность" subtitle="Лента событий всей системы в реальном времени." />
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <Segmented id="act" value={f} onChange={setF} options={[{ value: 'all', label: 'Все' }, { value: 'agents', label: 'Агенты' }, { value: 'tasks', label: 'Задачи' }, { value: 'errors', label: 'Ошибки' }, { value: 'system', label: 'Система' }]} />
        <select className="field w-auto" value={agent} onChange={e => setAgent(e.target.value)} aria-label="Агент">
          <option value="all">Все агенты</option>{agents.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
      </div>
      {!sections.length ? <Empty icon={Pulse} title="Событий нет" text="Измените фильтр — или запустите агента." /> : sections.map(s => (
        <section key={s.title} className="mb-8">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">{s.title} <span className="ml-1 font-normal">· {s.items.length}</span></h2>
          <Card className="p-2 sm:p-4">
            <ol className="relative">
              <span className="absolute bottom-3 left-[19px] top-3 w-px bg-line/10" aria-hidden />
              {s.items.slice(0, 80).map(e => {
                const I = EVENT_ICON[e.type]
                return (
                  <li key={e.id} className="relative flex items-start gap-4 rounded-xl px-2 py-2.5 hover:bg-line/[.03]">
                    <span className={cn('relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-lg ring-4 ring-panel', I.c)}><I.i size={15} /></span>
                    <span className="min-w-0 flex-1 pt-0.5 text-sm leading-snug">{e.text}</span>
                    <time className="shrink-0 pt-1 text-xs tabular-nums text-muted">{fmtTime(e.ts)}</time>
                  </li>
                )
              })}
            </ol>
          </Card>
        </section>
      ))}
    </div>
  )
}
