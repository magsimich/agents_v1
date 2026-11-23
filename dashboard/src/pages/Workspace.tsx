import { useNavigate } from 'react-router-dom'
import { Database, Download, RotateCcw, Users } from 'lucide-react'
import { useStore } from '../store/store'
import { Button, Card, PageHeader, Progress } from '../components/ui'
import { fmtNum } from '../lib/utils'

export default function Workspace() {
  const { settings, agents, tasks, events, live, resetData } = useStore()
  const nav = useNavigate()
  const exportData = () => {
    const blob = new Blob([JSON.stringify({ agents, tasks, events, settings }, null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob); a.download = 'nexus-export.json'; a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  }
  const maxItems = Math.max(1, ...(live?.sources ?? []).map(s => s.items))
  return (
    <div>
      <PageHeader title="Рабочее место" subtitle={`«${settings.workspaceName}» · участники, данные и источники.`}
        actions={<><Button onClick={exportData}><Download size={15} />Экспорт данных</Button><Button onClick={() => nav('/settings')}>Настройки</Button></>} />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2"><Users size={16} className="text-accent" /><h3 className="text-[15px] font-semibold">Участники</h3></div>
          <ul className="divide-y">{settings.members.map(m => (
            <li key={m.id} className="flex items-center gap-3 py-3">
              <span className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-violet to-cyan text-sm font-semibold text-white">{m.name[0]}</span>
              <div className="flex-1"><p className="text-sm font-medium">{m.name}</p><p className="text-xs text-muted">{m.role}</p></div></li>))}</ul>
        </Card>
        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2"><Database size={16} className="text-violet" /><h3 className="text-[15px] font-semibold">Хранилище</h3></div>
          <dl className="space-y-2.5 text-sm">
            {[['Агентов', agents.length], ['Задач', tasks.length], ['Событий', events.length]].map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd className="font-medium tabular-nums">{v}</dd></div>)}
          </dl>
          <p className="mt-4 text-xs leading-relaxed text-muted">Данные хранятся в LocalStorage браузера. Замените слой данных в <code className="rounded bg-line/10 px-1">src/store/store.tsx</code> на запросы к API.</p>
          <Button variant="danger" className="mt-4" onClick={() => { if (confirm('Вернуть демо-данные? Ваши агенты и задачи будут сброшены.')) resetData() }}><RotateCcw size={14} />Сбросить данные</Button>
        </Card>
        <Card className="p-5">
          <h3 className="mb-3 text-[15px] font-semibold">Источники income-agent</h3>
          {live?.ok && live.sources.length ? (
            <ul className="space-y-3">{live.sources.map(s => (
              <li key={s.source}><div className="mb-1 flex justify-between text-xs"><span className="truncate">{s.source}</span><span className="text-muted">{fmtNum(s.items)} · идей {s.ideas}</span></div><Progress value={(s.items / maxItems) * 100} /></li>))}</ul>
          ) : <p className="text-sm leading-relaxed text-muted">Нет живых данных. Запустите <code className="rounded bg-line/10 px-1">python export_status.py --watch 3</code> в папке income-agent — здесь появятся источники и воронка.</p>}
        </Card>
      </div>
    </div>
  )
}
