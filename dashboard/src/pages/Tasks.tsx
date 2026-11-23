import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Eye, ListChecks, Plus, RotateCcw, Square } from 'lucide-react'
import { useStore } from '../store/store'
import { useUI } from '../components/layout/AppLayout'
import { AgentIcon, Button, Card, Empty, Modal, PageHeader, PriorityTag, Progress, SearchInput, Skeleton, Tabs, TaskBadge } from '../components/ui'
import { ago, fmtDateTime, fmtDuration, PRIORITY_RANK } from '../lib/utils'
import type { Priority, Task, TaskStatus } from '../types'

type Sort = 'new' | 'priority' | 'progress' | 'duration'

const dur = (t: Task) => (t.startedAt ? (t.finishedAt ?? Date.now()) - t.startedAt : 0)

export default function Tasks() {
  const { tasks, agents, loading, retryTask, stopTask } = useStore()
  const { openTask } = useUI()
  const [sp] = useSearchParams()
  const [tab, setTab] = useState<TaskStatus | 'all'>('all')
  const [q, setQ] = useState(sp.get('q') ?? '')
  const [agent, setAgent] = useState('all')
  const [prio, setPrio] = useState<Priority | 'all'>('all')
  const [sort, setSort] = useState<Sort>('new')
  const [view, setView] = useState<Task | null>(null)
  useEffect(() => { setQ(sp.get('q') ?? '') }, [sp])

  const base = useMemo(() => tasks.filter(t =>
    (agent === 'all' || t.agentId === agent) && (prio === 'all' || t.priority === prio) &&
    (!q.trim() || (t.name + t.description + t.id).toLowerCase().includes(q.trim().toLowerCase()))), [tasks, agent, prio, q])
  const count = (s: TaskStatus | 'all') => base.filter(t => s === 'all' || t.status === s).length
  const list = useMemo(() => {
    const l = base.filter(t => tab === 'all' || t.status === tab)
    const by: Record<Sort, (a: Task, b: Task) => number> = {
      new: (a, b) => b.createdAt - a.createdAt,
      priority: (a, b) => PRIORITY_RANK[b.priority] - PRIORITY_RANK[a.priority] || b.createdAt - a.createdAt,
      progress: (a, b) => b.progress - a.progress,
      duration: (a, b) => dur(b) - dur(a),
    }
    return [...l].sort(by[sort])
  }, [base, tab, sort])
  const ag = (id: string) => agents.find(a => a.id === id)
  const live = view ? tasks.find(t => t.id === view.id) ?? view : null

  return (
    <div>
      <PageHeader title="Задачи" subtitle="Все задачи агентов: создавайте, перезапускайте и останавливайте."
        actions={<Button variant="primary" onClick={() => openTask()}><Plus size={16} />Новая задача</Button>} />
      <Tabs id="tasks" value={tab} onChange={setTab} tabs={[
        { value: 'all', label: 'Все', count: count('all') }, { value: 'running', label: 'Выполняются', count: count('running') },
        { value: 'completed', label: 'Завершены', count: count('completed') }, { value: 'failed', label: 'С ошибкой', count: count('failed') },
        { value: 'pending', label: 'В очереди', count: count('pending') }]} />
      <div className="my-5 flex flex-wrap items-center gap-3">
        <SearchInput className="w-full sm:w-72" value={q} onChange={setQ} placeholder="Поиск по задачам…" />
        <select className="field w-auto" value={agent} onChange={e => setAgent(e.target.value)} aria-label="Агент">
          <option value="all">Все агенты</option>{agents.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
        <select className="field w-auto" value={prio} onChange={e => setPrio(e.target.value as Priority | 'all')} aria-label="Приоритет">
          <option value="all">Любой приоритет</option><option value="critical">Критичный</option><option value="high">Высокий</option><option value="medium">Средний</option><option value="low">Низкий</option></select>
        <select className="field ml-auto w-auto" value={sort} onChange={e => setSort(e.target.value as Sort)} aria-label="Сортировка">
          <option value="new">Сначала новые</option><option value="priority">По приоритету</option><option value="progress">По прогрессу</option><option value="duration">По длительности</option></select>
      </div>

      {loading ? <div className="space-y-3">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-16" />)}</div>
        : !list.length ? <Empty icon={ListChecks} title="Задач не найдено" text="Попробуйте изменить фильтры или создайте новую задачу." action={<Button variant="primary" onClick={() => openTask()}><Plus size={15} />Новая задача</Button>} />
        : (
          <Card className="overflow-hidden">
            <div className="hidden grid-cols-[minmax(0,2.2fr)_minmax(0,1.3fr)_110px_100px_130px_110px_132px] gap-4 border-b px-5 py-3 text-xs font-medium uppercase tracking-wider text-muted xl:grid">
              <span>Задача</span><span>Агент</span><span>Статус</span><span>Время</span><span>Прогресс</span><span>Приоритет</span><span className="text-right">Действия</span>
            </div>
            <ul className="divide-y">
              {list.map(t => {
                const a = ag(t.agentId)
                return (
                  <li key={t.id} className="grid gap-x-4 gap-y-2 px-5 py-3.5 transition hover:bg-line/[.03] xl:grid-cols-[minmax(0,2.2fr)_minmax(0,1.3fr)_110px_100px_130px_110px_132px] xl:items-center">
                    <div className="min-w-0"><p className="truncate text-sm font-medium">{t.name}</p><p className="text-xs text-muted">{t.id} · создана {ago(t.createdAt)}</p></div>
                    <div className="flex min-w-0 items-center gap-2">{a ? <><AgentIcon agent={a} size={26} /><span className="truncate text-sm text-muted">{a.name}</span></> : <span className="text-sm text-muted">Агент удалён</span>}</div>
                    <div><TaskBadge status={t.status} /></div>
                    <span className="text-sm tabular-nums text-muted">{t.startedAt ? fmtDuration(dur(t)) : '—'}</span>
                    <div className="flex items-center gap-2"><Progress value={t.progress} tone={t.status === 'failed' ? 'bad' : t.status === 'completed' ? 'ok' : 'accent'} /><span className="w-8 text-right text-xs tabular-nums text-muted">{t.progress}%</span></div>
                    <PriorityTag p={t.priority} />
                    <div className="flex justify-end gap-1.5">
                      <Button size="sm" variant="secondary" className="px-2.5" aria-label="Просмотр" onClick={() => setView(t)}><Eye size={14} /></Button>
                      {(t.status === 'failed' || t.status === 'completed') && <Button size="sm" variant="secondary" className="px-2.5" aria-label="Перезапустить" onClick={() => retryTask(t.id)}><RotateCcw size={14} /></Button>}
                      {(t.status === 'running' || t.status === 'pending') && <Button size="sm" variant="danger" className="px-2.5" aria-label="Остановить" onClick={() => stopTask(t.id)}><Square size={13} fill="currentColor" /></Button>}
                    </div>
                  </li>
                )
              })}
            </ul>
          </Card>
        )}

      <Modal open={!!live} onClose={() => setView(null)} title={live?.name ?? ''} subtitle={live ? `${live.id} · ${ag(live.agentId)?.name ?? 'агент удалён'}` : ''}
        footer={live && <>
          {(live.status === 'running' || live.status === 'pending') && <Button variant="danger" onClick={() => stopTask(live.id)}><Square size={13} fill="currentColor" />Остановить</Button>}
          {(live.status === 'failed' || live.status === 'completed') && <Button variant="primary" onClick={() => retryTask(live.id)}><RotateCcw size={14} />Перезапустить</Button>}
          <Button onClick={() => setView(null)}>Закрыть</Button></>}>
        {live && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap items-center gap-3"><TaskBadge status={live.status} /><PriorityTag p={live.priority} /></div>
            <Progress value={live.progress} tone={live.status === 'failed' ? 'bad' : live.status === 'completed' ? 'ok' : 'accent'} />
            {live.description && <p className="text-muted">{live.description}</p>}
            {live.error && <p className="rounded-lg border border-bad/25 bg-bad/10 px-3 py-2 text-bad">{live.error}</p>}
            <dl className="grid grid-cols-2 gap-3">
              <div><dt className="text-xs text-muted">Создана</dt><dd>{fmtDateTime(live.createdAt)}</dd></div>
              <div><dt className="text-xs text-muted">Длительность</dt><dd>{live.startedAt ? fmtDuration(dur(live)) : '—'}</dd></div>
              <div><dt className="text-xs text-muted">Дедлайн</dt><dd>{live.deadline ? fmtDateTime(live.deadline) : 'не задан'}</dd></div>
              <div><dt className="text-xs text-muted">Завершена</dt><dd>{live.finishedAt ? fmtDateTime(live.finishedAt) : '—'}</dd></div>
            </dl>
            {live.instructions && <div><p className="text-xs text-muted">Инструкции</p><p className="mt-1 whitespace-pre-wrap">{live.instructions}</p></div>}
          </div>
        )}
      </Modal>
    </div>
  )
}
