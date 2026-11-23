import { useState, type ReactNode } from 'react'
import { Bell, Cpu, Eye, EyeOff, KeyRound, Palette, Plus, Settings2, Shield, Trash2, Users } from 'lucide-react'
import { useStore } from '../store/store'
import { Button, Card, Field, PageHeader, Segmented, Toggle } from '../components/ui'
import { cn, fmtDateTime, MODELS, uid } from '../lib/utils'
import type { Settings as S } from '../types'

type Section = 'general' | 'appearance' | 'models' | 'keys' | 'notifications' | 'workspace' | 'security'
const SECTIONS: { id: Section; label: string; icon: typeof Bell }[] = [
  { id: 'general', label: 'Основные', icon: Settings2 }, { id: 'appearance', label: 'Внешний вид', icon: Palette },
  { id: 'models', label: 'Модели', icon: Cpu }, { id: 'keys', label: 'API-ключи', icon: KeyRound },
  { id: 'notifications', label: 'Уведомления', icon: Bell }, { id: 'workspace', label: 'Рабочее место', icon: Users },
  { id: 'security', label: 'Безопасность', icon: Shield },
]

function Row({ title, text, children }: { title: string; text?: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 border-b py-4 last:border-0">
      <div className="min-w-0 flex-1 basis-56"><p className="text-sm font-medium">{title}</p>{text && <p className="mt-0.5 text-xs text-muted">{text}</p>}</div>
      <div className="shrink-0">{children}</div>
    </div>
  )
}

export default function Settings() {
  const { settings: s, updateSettings: up } = useStore()
  const [sec, setSec] = useState<Section>('general')
  const [show, setShow] = useState<Record<string, boolean>>({})
  const [keyForm, setKeyForm] = useState({ name: '', value: '' })
  const [saved, setSaved] = useState('')
  const [member, setMember] = useState('')
  const flash = (t: string) => { setSaved(t); setTimeout(() => setSaved(''), 1500) }
  const patch = (p: Partial<S>, msg = 'Сохранено') => { up(p); flash(msg) }
  const mask = (v: string) => v.length > 8 ? `${v.slice(0, 4)}${'•'.repeat(10)}${v.slice(-4)}` : '••••••••'

  return (
    <div>
      <PageHeader title="Настройки" subtitle="Изменения применяются сразу и сохраняются в браузере."
        actions={<span className={cn('text-sm text-ok transition-opacity', saved ? 'opacity-100' : 'opacity-0')} role="status">{saved || '—'}</span>} />
      <div className="grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <nav className="flex gap-1 overflow-x-auto lg:flex-col" aria-label="Разделы настроек">
          {SECTIONS.map(x => (
            <button key={x.id} onClick={() => setSec(x.id)}
              className={cn('flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-[10px] px-3 py-2 text-sm font-medium transition', sec === x.id ? 'bg-gradient-to-r from-accent/20 to-violet/10 text-fg ring-1 ring-accent/25' : 'text-muted hover:bg-line/5 hover:text-fg')}>
              <x.icon size={16} />{x.label}</button>))}
        </nav>

        <Card className="px-6 py-2">
          {sec === 'general' && <>
            <Row title="Имя профиля"><input className="field w-56" value={s.userName} onChange={e => patch({ userName: e.target.value || 'Владелец' }, 'Сохранено')} /></Row>
            <Row title="Должность"><input className="field w-56" value={s.userRole} onChange={e => up({ userRole: e.target.value })} /></Row>
            <Row title="Язык интерфейса" text="Сейчас переведён русский; английский — демонстрационная настройка."><Segmented id="lang" value={s.language} onChange={v => patch({ language: v })} options={[{ value: 'ru', label: 'RU' }, { value: 'en', label: 'EN' }]} /></Row>
            <Row title="Часовой пояс"><select className="field w-56" value={s.timezone} onChange={e => patch({ timezone: e.target.value })}>
              {['Europe/Moscow', 'Europe/Kyiv', 'Europe/London', 'Asia/Almaty', 'America/New_York', 'UTC'].map(z => <option key={z}>{z}</option>)}</select></Row>
          </>}

          {sec === 'appearance' && <>
            <Row title="Тема" text="Тёмная — основная."><Segmented id="theme" value={s.theme} onChange={v => patch({ theme: v })} options={[{ value: 'dark', label: 'Тёмная' }, { value: 'light', label: 'Светлая' }]} /></Row>
            <Row title="Акцентный цвет"><div className="flex gap-2">{([['blue', '#5b8cff'], ['violet', '#8b5cf6'], ['cyan', '#22d3ee']] as const).map(([k, c]) => (
              <button key={k} aria-label={`Акцент ${k}`} aria-pressed={s.accent === k} onClick={() => patch({ accent: k })} className={cn('h-8 w-8 rounded-full ring-offset-2 ring-offset-panel transition', s.accent === k && 'ring-2 ring-fg/70')} style={{ background: c }} />))}</div></Row>
            <Row title="Плотность" text="Компактный режим уменьшает отступы страниц."><Segmented id="dens" value={s.density} onChange={v => patch({ density: v })} options={[{ value: 'comfortable', label: 'Обычная' }, { value: 'compact', label: 'Компактная' }]} /></Row>
            <Row title="Анимации" text="Отключите, если интерфейс кажется медленным."><Toggle checked={s.animations} onChange={v => patch({ animations: v })} label="Анимации" /></Row>
            <Row title="Свёрнутое боковое меню"><Toggle checked={s.sidebarCollapsed} onChange={v => patch({ sidebarCollapsed: v })} label="Свернуть меню" /></Row>
          </>}

          {sec === 'models' && <>
            <Row title="Модель по умолчанию" text="Подставляется при создании агента."><select className="field w-60" value={s.defaultModel} onChange={e => patch({ defaultModel: e.target.value })}>{MODELS.map(m => <option key={m}>{m}</option>)}</select></Row>
            {MODELS.map(m => (
              <Row key={m} title={m} text={s.enabledModels.includes(m) ? 'Доступна для агентов' : 'Отключена'}>
                <Toggle checked={s.enabledModels.includes(m)} label={m} onChange={v => patch({ enabledModels: v ? [...s.enabledModels, m] : s.enabledModels.filter(x => x !== m) })} /></Row>))}
          </>}

          {sec === 'keys' && <>
            {s.apiKeys.map(k => (
              <Row key={k.id} title={k.name} text={`Создан ${fmtDateTime(k.created)}`}>
                <div className="flex items-center gap-2"><code className="rounded-lg bg-raised px-2.5 py-1.5 font-mono text-xs">{show[k.id] ? k.value : mask(k.value)}</code>
                  <Button size="sm" variant="secondary" className="px-2.5" aria-label="Показать" onClick={() => setShow({ ...show, [k.id]: !show[k.id] })}>{show[k.id] ? <EyeOff size={14} /> : <Eye size={14} />}</Button>
                  <Button size="sm" variant="danger" className="px-2.5" aria-label="Удалить ключ" onClick={() => patch({ apiKeys: s.apiKeys.filter(x => x.id !== k.id) }, 'Ключ удалён')}><Trash2 size={14} /></Button></div></Row>))}
            <div className="py-4">
              <p className="mb-3 text-sm font-medium">Добавить ключ</p>
              <div className="flex flex-wrap gap-2">
                <input className="field w-full sm:w-52" placeholder="Название" value={keyForm.name} onChange={e => setKeyForm({ ...keyForm, name: e.target.value })} />
                <input className="field min-w-0 flex-1" placeholder="Значение ключа" type="password" autoComplete="off" value={keyForm.value} onChange={e => setKeyForm({ ...keyForm, value: e.target.value })} />
                <Button variant="primary" disabled={!keyForm.name.trim() || !keyForm.value.trim()} onClick={() => { patch({ apiKeys: [...s.apiKeys, { id: uid('k'), name: keyForm.name.trim(), value: keyForm.value.trim(), created: Date.now() }] }, 'Ключ добавлен'); setKeyForm({ name: '', value: '' }) }}><Plus size={15} />Добавить</Button>
              </div>
              <p className="mt-3 text-xs text-muted">Ключи хранятся только в LocalStorage этого браузера. Для настоящих ключей используйте backend или .env — не коммитьте их в репозиторий.</p>
            </div>
          </>}

          {sec === 'notifications' && (['task_completed', 'agent_error', 'agent_started', 'agent_stopped'] as const).map(k => (
            <Row key={k} title={{ task_completed: 'Задача завершена', agent_error: 'Ошибки агентов', agent_started: 'Агент запущен', agent_stopped: 'Агент остановлен' }[k]}
              text="Показывать в колокольчике"><Toggle checked={s.notify[k]} label={k} onChange={v => patch({ notify: { ...s.notify, [k]: v } })} /></Row>))}

          {sec === 'workspace' && <>
            <Row title="Название рабочего пространства"><input className="field w-64" value={s.workspaceName} onChange={e => up({ workspaceName: e.target.value || 'Workspace' })} /></Row>
            {s.members.map(m => (
              <Row key={m.id} title={m.name} text={m.role}>
                <Button size="sm" variant="danger" disabled={s.members.length <= 1} onClick={() => patch({ members: s.members.filter(x => x.id !== m.id) }, 'Участник удалён')}><Trash2 size={14} />Убрать</Button></Row>))}
            <div className="flex gap-2 py-4"><input className="field" placeholder="Имя нового участника" value={member} onChange={e => setMember(e.target.value)} />
              <Button variant="primary" disabled={!member.trim()} onClick={() => { patch({ members: [...s.members, { id: uid('m'), name: member.trim(), role: 'Наблюдатель' }] }, 'Участник добавлен'); setMember('') }}><Plus size={15} />Добавить</Button></div>
          </>}

          {sec === 'security' && <>
            <Row title="Двухфакторная аутентификация" text="Демонстрационная настройка: подключите к вашему провайдеру входа."><Toggle checked={s.twoFactor} onChange={v => patch({ twoFactor: v })} label="2FA" /></Row>
            <Row title="Автовыход через" text="Минут бездействия"><select className="field w-40" value={s.sessionTimeout} onChange={e => patch({ sessionTimeout: +e.target.value })}>{[15, 30, 60, 240].map(n => <option key={n} value={n}>{n} мин</option>)}</select></Row>
            <Row title="Сбросить все настройки" text="Вернуть значения по умолчанию (агенты и задачи не затрагиваются)."><Button variant="danger" onClick={() => { if (confirm('Сбросить настройки?')) patch({ theme: 'dark', accent: 'blue', animations: true, density: 'comfortable', sidebarCollapsed: false, notify: { task_completed: true, agent_error: true, agent_started: true, agent_stopped: true } }, 'Настройки сброшены') }}>Сбросить</Button></Row>
          </>}
        </Card>
      </div>
    </div>
  )
}
