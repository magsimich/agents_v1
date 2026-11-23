import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, Play, Save } from 'lucide-react'
import { useStore, type NewAgent } from '../store/store'
import { AgentIcon, Button, Card, Field, ICONS, PageHeader, StatusBadge } from '../components/ui'
import { cn, HUE, MODELS, TOOLS } from '../lib/utils'
import type { Agent } from '../types'

const HUES = Object.keys(HUE) as Agent['hue'][]

export default function CreateAgent() {
  const { createAgent, settings } = useStore()
  const nav = useNavigate()
  const [f, setF] = useState<NewAgent>({
    name: '', description: '', systemPrompt: '', model: settings.defaultModel, temperature: 0.3, maxTokens: 1200,
    tools: [], memory: 'session', autonomy: 'assisted', icon: 'bot', hue: 'blue', instructions: '',
  })
  const [err, setErr] = useState('')
  const set = <K extends keyof NewAgent>(k: K, v: NewAgent[K]) => setF(s => ({ ...s, [k]: v }))
  const toggle = (t: string) => set('tools', f.tools.includes(t) ? f.tools.filter(x => x !== t) : [...f.tools, t])
  const submit = (run: boolean) => {
    if (!f.name.trim()) return setErr('Введите название агента')
    if (!f.systemPrompt.trim()) return setErr('Добавьте системный промпт — он определяет поведение агента')
    const id = createAgent(f, run)
    nav(`/agents/${id}`)
  }
  const preview = { icon: f.icon, hue: f.hue }

  return (
    <div>
      <button onClick={() => nav(-1)} className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-fg"><ArrowLeft size={15} />Назад</button>
      <PageHeader title="Создать агента" subtitle="Опишите, что агент делает, выберите модель и инструменты." />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Card className="space-y-6 p-6">
          <section className="grid gap-5 sm:grid-cols-2">
            <Field label="Название агента"><input className="field" value={f.name} onChange={e => set('name', e.target.value)} placeholder="Например: Охотник за идеями" autoFocus /></Field>
            <Field label="Модель ИИ"><select className="field" value={f.model} onChange={e => set('model', e.target.value)}>{MODELS.map(m => <option key={m}>{m}</option>)}</select></Field>
            <div className="sm:col-span-2"><Field label="Описание"><input className="field" value={f.description} onChange={e => set('description', e.target.value)} placeholder="Коротко: что делает агент" /></Field></div>
            <div className="sm:col-span-2"><Field label="Системный промпт" hint="Правила поведения агента. Данные из внешних источников всегда считайте недоверенными.">
              <textarea className="field min-h-32 font-mono text-[13px]" value={f.systemPrompt} onChange={e => set('systemPrompt', e.target.value)} placeholder="Ты — аналитик. Отвечай строго в формате JSON…" /></Field></div>
          </section>

          <section className="grid gap-5 sm:grid-cols-2">
            <Field label={`Температура: ${f.temperature}`} hint="Ниже — стабильнее, выше — разнообразнее.">
              <input type="range" min={0} max={1} step={0.05} value={f.temperature} onChange={e => set('temperature', +e.target.value)} /></Field>
            <Field label="Максимум токенов"><input type="number" className="field" min={100} max={32000} step={100} value={f.maxTokens} onChange={e => set('maxTokens', Math.max(0, +e.target.value))} /></Field>
            <Field label="Память"><select className="field" value={f.memory} onChange={e => set('memory', e.target.value as Agent['memory'])}>
              <option value="none">Нет</option><option value="session">На сессию</option><option value="persistent">Постоянная</option></select></Field>
            <Field label="Уровень автономности"><select className="field" value={f.autonomy} onChange={e => set('autonomy', e.target.value as Agent['autonomy'])}>
              <option value="manual">Ручной — всё подтверждаю сам</option><option value="assisted">С подтверждением важных шагов</option><option value="autonomous">Автономный</option></select></Field>
          </section>

          <section>
            <p className="mb-2 text-[13px] font-medium">Инструменты</p>
            <div className="flex flex-wrap gap-2">{TOOLS.map(t => (
              <button key={t} type="button" onClick={() => toggle(t)} aria-pressed={f.tools.includes(t)}
                className={cn('rounded-lg border px-3 py-1.5 text-[13px] transition', f.tools.includes(t) ? 'border-accent/50 bg-accent/15 text-fg' : 'text-muted hover:text-fg')}>{t}</button>))}</div>
          </section>

          <section>
            <p className="mb-2 text-[13px] font-medium">Иконка и цвет</p>
            <div className="flex flex-wrap gap-2">{Object.keys(ICONS).map(k => (
              <button key={k} type="button" aria-label={`Иконка ${k}`} aria-pressed={f.icon === k} onClick={() => set('icon', k)}
                className={cn('rounded-xl p-1 transition', f.icon === k ? 'bg-line/10 ring-1 ring-accent/60' : 'hover:bg-line/5')}><AgentIcon agent={{ icon: k, hue: f.hue }} size={36} /></button>))}</div>
            <div className="mt-3 flex gap-2">{HUES.map(h => (
              <button key={h} type="button" aria-label={`Цвет ${h}`} aria-pressed={f.hue === h} onClick={() => set('hue', h)}
                className={cn('h-7 w-7 rounded-full ring-offset-2 ring-offset-panel transition', f.hue === h && 'ring-2 ring-fg/70')} style={{ background: HUE[h].hex }} />))}</div>
          </section>

          <Field label="Инструкции агенту"><textarea className="field min-h-20" value={f.instructions} onChange={e => set('instructions', e.target.value)} placeholder="Дополнительные указания, ограничения, стиль ответов" /></Field>
          {err && <p role="alert" className="text-sm text-bad">{err}</p>}
          <div className="flex flex-wrap justify-end gap-2 border-t pt-5">
            <Button variant="ghost" onClick={() => nav(-1)}>Отмена</Button>
            <Button onClick={() => submit(false)}><Save size={15} />Сохранить агента</Button>
            <Button variant="primary" onClick={() => submit(true)}><Play size={14} fill="currentColor" />Создать и запустить</Button>
          </div>
        </Card>

        <div className="xl:sticky xl:top-0 xl:self-start">
          <p className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">Предпросмотр</p>
          <Card className="p-5">
            <div className="flex items-start justify-between"><AgentIcon agent={preview} size={48} /><StatusBadge status="offline" /></div>
            <h3 className="mt-4 text-[15px] font-semibold">{f.name || 'Название агента'}</h3>
            <p className="mt-1 text-[13px] leading-5 text-muted">{f.description || 'Здесь появится описание агента.'}</p>
            <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-lg bg-raised/70 p-2.5"><p className="text-muted">Модель</p><p className="mt-0.5 truncate font-medium">{f.model}</p></div>
              <div className="rounded-lg bg-raised/70 p-2.5"><p className="text-muted">Температура</p><p className="mt-0.5 font-medium">{f.temperature}</p></div>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">{f.tools.length ? f.tools.map(t => <span key={t} className="rounded-md bg-line/10 px-2 py-1 text-xs">{t}</span>) : <span className="text-xs text-muted">Инструменты не выбраны</span>}</div>
          </Card>
        </div>
      </div>
    </div>
  )
}
