import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowLeft, Brain, Copy, Pencil, Play, Plus, Save, Square, Trash2, Zap } from 'lucide-react'
import { useStore } from '../store/store'
import { useUI } from '../components/layout/AppLayout'
import { AXIS, ChartTooltip, GRID } from '../components/charts'
import { AgentIcon, Button, Card, Empty, Field, Modal, Progress, SearchInput, Segmented, StatusBadge, Tabs, TaskBadge, Toggle } from '../components/ui'
import { buildSeries } from '../lib/analytics'
import { ago, cn, fmtDateTime, fmtDuration, fmtNum, fmtTime, MODELS, TOOLS, uid } from '../lib/utils'
import type { Agent, LogLevel } from '../types'

type Tab = 'overview' | 'tasks' | 'logs' | 'memory' | 'settings'
const LVL: Record<LogLevel, string> = { INFO: 'text-cyan', WARN: 'text-warn', ERROR: 'text-bad', DEBUG: 'text-muted' }

/* ───────── Логи ───────── */
function Logs({ agent }: { agent: Agent }) {
  const { logs, clearLogs } = useStore()
  const [q, setQ] = useState('')
  const [lvl, setLvl] = useState<LogLevel | 'ALL'>('ALL')
  const [auto, setAuto] = useState(true)
  const [copied, setCopied] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const all = logs[agent.id] ?? []
  const shown = useMemo(() => all.filter(l => (lvl === 'ALL' || l.level === lvl) && (!q || l.msg.toLowerCase().includes(q.toLowerCase()))), [all, lvl, q])
  useEffect(() => { if (auto && box.current) box.current.scrollTop = box.current.scrollHeight }, [shown.length, auto])
  const copy = async () => {
    const text = shown.map(l => `${fmtTime(l.ts)} ${l.level.padEnd(5)} ${l.msg}`).join('\n')
    try { await navigator.clipboard.writeText(text) } catch {
      const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove()
    }
    setCopied(true); setTimeout(() => setCopied(false), 1500)
  }
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-3 border-b p-3">
        <SearchInput className="w-full sm:w-64" value={q} onChange={setQ} placeholder="Поиск в логах…" />
        <select className="field w-auto" value={lvl} onChange={e => setLvl(e.target.value as LogLevel | 'ALL')} aria-label="Уровень">
          {['ALL', 'INFO', 'WARN', 'ERROR', 'DEBUG'].map(l => <option key={l} value={l}>{l === 'ALL' ? 'Все уровни' : l}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm text-muted"><Toggle checked={auto} onChange={setAuto} label="Автопрокрутка" />Автопрокрутка</label>
        <div className="ml-auto flex gap-2">
          <Button size="sm" onClick={copy}><Copy size={14} />{copied ? 'Скопировано' : 'Копировать'}</Button>
          <Button size="sm" variant="danger" onClick={() => clearLogs(agent.id)}><Trash2 size={14} />Очистить</Button>
        </div>
      </div>
      <div ref={box} className="h-[460px] overflow-auto bg-black/40 p-4 font-mono text-[12.5px] leading-6" role="log" aria-live="polite">
        {!shown.length && <p className="text-muted">Нет записей{q || lvl !== 'ALL' ? ' по этому фильтру' : ''}.</p>}
        {shown.map(l => (
          <div key={l.id} className="flex gap-3 whitespace-pre-wrap break-words">
            <span className="shrink-0 text-muted/70">{fmtTime(l.ts)}</span>
            <span className={cn('w-12 shrink-0 font-medium', LVL[l.level])}>{l.level}</span>
            <span className={cn(l.level === 'ERROR' && 'text-bad')}>{l.msg}</span>
          </div>
        ))}
        {agent.status === 'running' && <div className="mt-1 text-ok"><span className="animate-pulseDot">▍</span></div>}
      </div>
    </Card>
  )
}

/* ───────── Память ───────── */
function Memory({ agent }: { agent: Agent }) {
  const key = `nexus.mem.${agent.id}`
  const [items, setItems] = useState<{ id: string; text: string }[]>(() => {
    try { const r = localStorage.getItem(key); if (r) return JSON.parse(r) } catch { /* */ }
    return agent.memory === 'none' ? [] : [
      { id: uid('m'), text: 'Владелец живёт в России, бюджет 100–500 $, до 5 часов в неделю.' },
      { id: uid('m'), text: 'Предпочитать идеи, которые реализует один человек без команды.' },
    ]
  })
  const [txt, setTxt] = useState('')
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(items)) } catch { /* */ } }, [items, key])
  if (agent.memory === 'none') return <Empty icon={Brain} title="Память отключена" text="Включите память в настройках агента, чтобы он помнил контекст между запусками." />
  const add = () => { if (txt.trim()) { setItems([{ id: uid('m'), text: txt.trim() }, ...items]); setTxt('') } }
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
      <Card className="p-5">
        <div className="mb-4 flex gap-2">
          <input className="field" value={txt} onChange={e => setTxt(e.target.value)} onKeyDown={e => e.key === 'Enter' && add()} placeholder="Добавить факт в память агента…" />
          <Button variant="primary" onClick={add}><Plus size={15} />Добавить</Button>
        </div>
        {!items.length && <p className="py-6 text-center text-sm text-muted">Память пуста</p>}
        <ul className="space-y-2">
          {items.map(m => (
            <li key={m.id} className="group flex items-start gap-3 rounded-xl bg-raised/70 p-3 text-sm">
              <Brain size={15} className="mt-0.5 shrink-0 text-violet" /><span className="flex-1">{m.text}</span>
              <button aria-label="Удалить" onClick={() => setItems(items.filter(x => x.id !== m.id))} className="text-muted opacity-0 transition hover:text-bad group-hover:opacity-100"><Trash2 size={14} /></button>
            </li>
          ))}
        </ul>
      </Card>
      <Card className="h-fit p-5 text-sm">
        <p className="font-medium">Режим памяти</p>
        <p className="mt-1 text-muted">{agent.memory === 'persistent' ? 'Постоянная: факты сохраняются между запусками.' : 'На сессию: очищается при остановке.'}</p>
        <p className="mt-4 font-medium">Записей</p><p className="mt-1 text-2xl font-semibold">{items.length}</p>
      </Card>
    </div>
  )
}

/* ───────── Настройки агента ───────── */
function AgentSettings({ agent }: { agent: Agent }) {
  const { updateAgent } = useStore()
  const [f, setF] = useState(agent)
  const [saved, setSaved] = useState(false)
  useEffect(() => setF(agent), [agent.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const save = () => {
    updateAgent(agent.id, { name: f.name.trim() || agent.name, description: f.description, model: f.model, temperature: f.temperature, maxTokens: f.maxTokens, systemPrompt: f.systemPrompt, tools: f.tools, memory: f.memory, autonomy: f.autonomy, instructions: f.instructions })
    setSaved(true); setTimeout(() => setSaved(false), 1600)
  }
  const toggleTool = (t: string) => setF({ ...f, tools: f.tools.includes(t) ? f.tools.filter(x => x !== t) : [...f.tools, t] })
  return (
    <Card className="p-5">
      <div className="grid gap-5 lg:grid-cols-2">
        <Field label="Название"><input className="field" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Модель"><select className="field" value={f.model} onChange={e => setF({ ...f, model: e.target.value })}>{Array.from(new Set([f.model, ...MODELS])).map(m => <option key={m}>{m}</option>)}</select></Field>
        <div className="lg:col-span-2"><Field label="Описание"><textarea className="field min-h-16" value={f.description} onChange={e => setF({ ...f, description: e.target.value })} /></Field></div>
        <div className="lg:col-span-2"><Field label="Системный промпт"><textarea className="field min-h-28 font-mono text-[13px]" value={f.systemPrompt} onChange={e => setF({ ...f, systemPrompt: e.target.value })} /></Field></div>
        <Field label={`Температура: ${f.temperature}`}><input type="range" min={0} max={1} step={0.05} value={f.temperature} onChange={e => setF({ ...f, temperature: +e.target.value })} /></Field>
        <Field label="Макс. токенов"><input type="number" className="field" min={0} max={32000} value={f.maxTokens} onChange={e => setF({ ...f, maxTokens: Math.max(0, +e.target.value) })} /></Field>
        <Field label="Память"><select className="field" value={f.memory} onChange={e => setF({ ...f, memory: e.target.value as Agent['memory'] })}><option value="none">Нет</option><option value="session">На сессию</option><option value="persistent">Постоянная</option></select></Field>
        <Field label="Автономность"><select className="field" value={f.autonomy} onChange={e => setF({ ...f, autonomy: e.target.value as Agent['autonomy'] })}><option value="manual">Ручной режим</option><option value="assisted">С подтверждением</option><option value="autonomous">Автономный</option></select></Field>
        <div className="lg:col-span-2">
          <p className="mb-2 text-[13px] font-medium">Инструменты</p>
          <div className="flex flex-wrap gap-2">{TOOLS.map(t => (
            <button key={t} type="button" onClick={() => toggleTool(t)} className={cn('rounded-lg border px-3 py-1.5 text-[13px] transition', f.tools.includes(t) ? 'border-accent/50 bg-accent/15 text-fg' : 'text-muted hover:text-fg')}>{t}</button>))}</div>
        </div>
        <div className="lg:col-span-2"><Field label="Инструкции"><textarea className="field min-h-20" value={f.instructions} onChange={e => setF({ ...f, instructions: e.target.value })} /></Field></div>
      </div>
      <div className="mt-5 flex items-center justify-end gap-3 border-t pt-4">
        {saved && <span className="text-sm text-ok">Сохранено</span>}
        <Button variant="ghost" onClick={() => setF(agent)}>Сбросить</Button>
        <Button variant="primary" onClick={save}><Save size={15} />Сохранить</Button>
      </div>
    </Card>
  )
}

/* ───────── Страница ───────── */
export default function AgentDetail() {
  const { id } = useParams()
  const { agents, tasks, events, startAgent, stopAgent, deleteAgent } = useStore()
  const { openTask } = useUI()
  const nav = useNavigate()
  const [sp, setSp] = useSearchParams()
  const [confirm, setConfirm] = useState(false)
  const agent = agents.find(a => a.id === id)
  const tab = (sp.get('tab') ?? 'overview') as Tab
  const setTab = (t: Tab) => setSp(t === 'overview' ? {} : { tab: t }, { replace: true })
  const mine = useMemo(() => tasks.filter(t => t.agentId === id), [tasks, id])
  const series = useMemo(() => (agent ? buildSeries([agent], '7D') : []), [agent?.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const [tf, setTf] = useState<'all' | 'running' | 'pending' | 'completed' | 'failed'>('all')

  if (!agent) return <Empty icon={Brain} title="Агент не найден" text="Возможно, он был удалён." action={<Button onClick={() => nav('/agents')}><ArrowLeft size={15} />К списку агентов</Button>} />
  const running = agent.status === 'running'
  const current = mine.filter(t => t.status === 'running')
  const last = mine.find(t => t.status === 'completed' || t.status === 'failed')
  const history = mine.filter(t => t.status === 'completed' || t.status === 'failed').slice(0, 6)

  return (
    <div>
      <Link to="/agents" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-fg"><ArrowLeft size={15} />Все агенты</Link>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-4">
          <AgentIcon agent={agent} size={56} />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-3"><h1 className="truncate text-2xl font-semibold tracking-tight">{agent.name}</h1><StatusBadge status={agent.status} /></div>
            <p className="mt-1 text-sm text-muted">{agent.model} · создан {fmtDateTime(agent.createdAt)}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {running ? <Button variant="danger" onClick={() => stopAgent(agent.id)}><Square size={14} fill="currentColor" />Остановить</Button>
            : <Button variant="primary" onClick={() => startAgent(agent.id)}><Play size={14} fill="currentColor" />Запустить</Button>}
          <Button onClick={() => setTab('settings')}><Pencil size={14} />Изменить</Button>
          <Button variant="danger" onClick={() => setConfirm(true)}><Trash2 size={14} />Удалить</Button>
        </div>
      </div>

      <Tabs id="agent" value={tab} onChange={setTab} tabs={[
        { value: 'overview', label: 'Обзор' }, { value: 'tasks', label: 'Задачи', count: mine.length },
        { value: 'logs', label: 'Логи' }, { value: 'memory', label: 'Память' }, { value: 'settings', label: 'Настройки' }]} />

      <div className="pt-6">
        {tab === 'overview' && (
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {[['Задач выполнено', fmtNum(agent.tasksCompleted)], ['Успешность', `${agent.successRate}%`], ['Среднее время', `${(agent.avgMs / 1000).toFixed(1)} с`], ['Токены', fmtNum(agent.tokens)]].map(([k, v]) => (
                  <Card key={k} className="p-4"><p className="text-xs text-muted">{k}</p><p className="mt-1.5 text-2xl font-semibold tabular-nums">{v}</p></Card>))}
              </div>
              <Card className="p-5">
                <h3 className="mb-1 text-[15px] font-semibold">Производительность</h3><p className="mb-3 text-xs text-muted">Задач в день, 7 дней</p>
                <div className="h-56"><ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={series} margin={{ left: -18, right: 6, top: 6 }}>
                    <defs><linearGradient id="adg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#22d3ee" stopOpacity=".4" /><stop offset="1" stopColor="#22d3ee" stopOpacity="0" /></linearGradient></defs>
                    <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="label" {...AXIS} /><YAxis {...AXIS} />
                    <Tooltip content={<ChartTooltip />} /><Area type="monotone" dataKey="total" name="Задач" stroke="#22d3ee" strokeWidth={2.2} fill="url(#adg)" />
                  </AreaChart></ResponsiveContainer></div>
              </Card>
              <Card className="p-5">
                <h3 className="mb-3 text-[15px] font-semibold">История выполнения</h3>
                {!history.length ? <p className="py-4 text-sm text-muted">Пока нет завершённых задач.</p> : (
                  <ul className="divide-y">{history.map(t => (
                    <li key={t.id} className="flex items-center gap-3 py-2.5 text-sm">
                      <TaskBadge status={t.status} /><span className="min-w-0 flex-1 truncate">{t.name}</span>
                      <span className="hidden text-xs text-muted sm:block">{t.finishedAt && t.startedAt ? fmtDuration(t.finishedAt - t.startedAt) : ''}</span>
                      <span className="text-xs text-muted">{t.finishedAt ? ago(t.finishedAt) : ''}</span></li>))}</ul>)}
              </Card>
            </div>
            <div className="space-y-5">
              <Card className="p-5 text-sm">
                <h3 className="mb-3 text-[15px] font-semibold">Информация</h3>
                <p className="leading-6 text-muted">{agent.description}</p>
                <dl className="mt-4 space-y-2.5">
                  {[['Статус', <StatusBadge key="s" status={agent.status} />], ['Последняя активность', ago(agent.lastActive)], ['Память', { none: 'Нет', session: 'На сессию', persistent: 'Постоянная' }[agent.memory]],
                    ['Автономность', { manual: 'Ручной режим', assisted: 'С подтверждением', autonomous: 'Автономный' }[agent.autonomy]], ['CPU / память', `${agent.cpu}% / ${agent.mem} МБ`]].map(([k, v], i) => (
                    <div key={i} className="flex items-center justify-between gap-3"><dt className="text-muted">{k}</dt><dd className="text-right font-medium">{v}</dd></div>))}
                </dl>
                <div className="mt-4 flex flex-wrap gap-1.5">{agent.tools.map(t => <span key={t} className="rounded-md bg-line/10 px-2 py-1 text-xs">{t}</span>)}</div>
              </Card>
              <Card className="p-5">
                <div className="mb-3 flex items-center justify-between"><h3 className="text-[15px] font-semibold">Текущие процессы</h3><Button size="sm" onClick={() => openTask(agent.id)}><Zap size={13} />Задача</Button></div>
                {!current.length ? <p className="text-sm text-muted">{running ? 'Агент ждёт новую задачу.' : 'Агент не запущен.'}</p> : current.map(t => (
                  <div key={t.id} className="mb-3 last:mb-0"><div className="mb-1.5 flex justify-between gap-3 text-[13px]"><span className="truncate">{t.name}</span><span className="tabular-nums text-muted">{t.progress}%</span></div><Progress value={t.progress} /></div>))}
              </Card>
              <Card className="p-5 text-sm">
                <h3 className="mb-2 text-[15px] font-semibold">Последняя задача</h3>
                {last ? <><p>{last.name}</p><div className="mt-2 flex items-center gap-2"><TaskBadge status={last.status} /><span className="text-xs text-muted">{last.finishedAt ? ago(last.finishedAt) : ''}</span></div></> : <p className="text-muted">Задач ещё не было.</p>}
                {events.find(e => e.agentId === agent.id) && <p className="mt-3 border-t pt-3 text-xs text-muted">Событие: {events.find(e => e.agentId === agent.id)!.text}</p>}
              </Card>
            </div>
          </div>
        )}

        {tab === 'tasks' && (
          <div>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <Segmented id="agtasks" value={tf} onChange={setTf} options={[{ value: 'all', label: 'Все' }, { value: 'running', label: 'В работе' }, { value: 'pending', label: 'Очередь' }, { value: 'completed', label: 'Готово' }, { value: 'failed', label: 'Ошибки' }]} />
              <Button variant="primary" onClick={() => openTask(agent.id)}><Plus size={15} />Новая задача</Button>
            </div>
            {!mine.filter(t => tf === 'all' || t.status === tf).length ? <Empty icon={Zap} title="Задач нет" text="Создайте задачу для этого агента." /> : (
              <Card className="divide-y">{mine.filter(t => tf === 'all' || t.status === tf).map(t => (
                <div key={t.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 p-4">
                  <div className="min-w-0 flex-1 basis-56"><p className="truncate text-sm font-medium">{t.name}</p><p className="text-xs text-muted">{t.id} · {fmtDateTime(t.createdAt)}</p></div>
                  <TaskBadge status={t.status} /><div className="w-32"><Progress value={t.progress} tone={t.status === 'failed' ? 'bad' : t.status === 'completed' ? 'ok' : 'accent'} /></div></div>))}</Card>)}
          </div>
        )}
        {tab === 'logs' && <Logs agent={agent} />}
        {tab === 'memory' && <Memory agent={agent} />}
        {tab === 'settings' && <AgentSettings agent={agent} />}
      </div>

      <Modal open={confirm} onClose={() => setConfirm(false)} title="Удалить агента?" subtitle={`«${agent.name}» и все его задачи будут удалены. Это действие нельзя отменить.`}
        footer={<><Button variant="ghost" onClick={() => setConfirm(false)}>Отмена</Button><Button variant="danger" onClick={() => { deleteAgent(agent.id); nav('/agents') }}><Trash2 size={14} />Удалить</Button></>}>
        <p className="text-sm text-muted">Если нужно просто приостановить работу — используйте кнопку «Остановить».</p>
      </Modal>
    </div>
  )
}
