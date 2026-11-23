import { useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Bot, Download, LayoutGrid, List, Plus } from 'lucide-react'
import { useStore } from '../store/store'
import AgentCard from '../components/AgentCard'
import { Button, Empty, PageHeader, SearchInput, Segmented, Skeleton } from '../components/ui'
import { MODELS, STATUS_LABEL } from '../lib/utils'
import type { Agent, AgentStatus } from '../types'

export default function Agents() {
  const { agents, loading, createAgent } = useStore()
  const nav = useNavigate()
  const [sp, setSp] = useSearchParams()
  const [q, setQ] = useState('')
  const [model, setModel] = useState('all')
  const [view, setView] = useState<'grid' | 'list'>(() => {
    try { return (localStorage.getItem('nexus.view') as 'grid' | 'list') || 'grid' } catch { return 'grid' }
  })
  const status = (sp.get('filter') ?? 'all') as AgentStatus | 'all'
  const setStatus = (v: string) => {
    const n = new URLSearchParams(sp)
    if (v === 'all') n.delete('filter'); else n.set('filter', v)
    setSp(n)
  }
  const changeView = (v: 'grid' | 'list') => { setView(v); try { localStorage.setItem('nexus.view', v) } catch { /* */ } }

  const list = useMemo(() => agents.filter(a =>
    (status === 'all' || a.status === status) && (model === 'all' || a.model === model) &&
    (!q.trim() || (a.name + a.description + a.model).toLowerCase().includes(q.trim().toLowerCase()))), [agents, status, model, q])

  const importAgent = () => {
    const inp = document.createElement('input')
    inp.type = 'file'; inp.accept = 'application/json'
    inp.onchange = async () => {
      const f = inp.files?.[0]
      if (!f) return
      try {
        const j = JSON.parse(await f.text()) as Partial<Agent>
        const id = createAgent({
          name: j.name ?? 'Импортированный агент', description: j.description ?? '', systemPrompt: j.systemPrompt ?? '',
          model: j.model ?? MODELS[0], temperature: j.temperature ?? 0.3, maxTokens: j.maxTokens ?? 1000, tools: j.tools ?? [],
          memory: j.memory ?? 'session', autonomy: j.autonomy ?? 'assisted', icon: j.icon ?? 'bot', hue: j.hue ?? 'blue',
          instructions: j.instructions ?? '',
        })
        nav(`/agents/${id}`)
      } catch { alert('Не удалось прочитать файл: нужен JSON с полями агента.') }
    }
    inp.click()
  }

  const statuses: (AgentStatus | 'all')[] = ['all', 'running', 'idle', 'online', 'paused', 'offline', 'error']
  return (
    <div>
      <PageHeader title="Агенты" subtitle="Управляйте агентами, следите за их работой и запускайте их."
        actions={<><Button onClick={importAgent}><Download size={15} />Импорт</Button><Button variant="primary" onClick={() => nav('/agents/new')}><Plus size={16} />Создать агента</Button></>} />
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <SearchInput className="w-full sm:w-72" value={q} onChange={setQ} placeholder="Поиск по агентам…" />
        <select className="field w-auto" value={status} onChange={e => setStatus(e.target.value)} aria-label="Фильтр по статусу">
          {statuses.map(s => <option key={s} value={s}>{s === 'all' ? 'Все статусы' : STATUS_LABEL[s]}</option>)}
        </select>
        <select className="field w-auto" value={model} onChange={e => setModel(e.target.value)} aria-label="Фильтр по модели">
          <option value="all">Все модели</option>
          {Array.from(new Set(agents.map(a => a.model))).map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        <div className="ml-auto">
          <Segmented id="view" value={view} onChange={changeView}
            options={[{ value: 'grid', label: <><LayoutGrid size={14} />Сетка</> }, { value: 'list', label: <><List size={14} />Список</> }]} />
        </div>
      </div>
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-64" />)}</div>
      ) : !list.length ? (
        <Empty icon={Bot} title="Агенты не найдены" text="Измените фильтры или создайте нового агента."
          action={<Button variant="primary" onClick={() => nav('/agents/new')}><Plus size={15} />Создать агента</Button>} />
      ) : view === 'grid' ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{list.map((a, i) => <AgentCard key={a.id} agent={a} index={i} />)}</div>
      ) : (
        <div className="space-y-3">{list.map((a, i) => <AgentCard key={a.id} agent={a} index={i} list />)}</div>
      )}
    </div>
  )
}
