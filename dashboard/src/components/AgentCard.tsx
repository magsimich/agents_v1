import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowUpRight, Cpu, MemoryStick, Play, Settings as Gear, Square } from 'lucide-react'
import type { Agent } from '../types'
import { useStore } from '../store/store'
import { AgentIcon, Button, Card, StatusBadge } from './ui'
import { ago, cn, fmtNum, HUE } from '../lib/utils'

export function AgentControls({ agent, compact }: { agent: Agent; compact?: boolean }) {
  const { startAgent, stopAgent } = useStore()
  const nav = useNavigate()
  const running = agent.status === 'running'
  const stop = (e: React.MouseEvent) => e.stopPropagation()
  return (
    <div className="flex items-center gap-1.5" onClick={stop}>
      {running ? (
        <Button size="sm" variant="danger" onClick={() => stopAgent(agent.id)} aria-label={`Остановить ${agent.name}`}><Square size={13} fill="currentColor" />{!compact && 'Стоп'}</Button>
      ) : (
        <Button size="sm" variant="primary" onClick={() => startAgent(agent.id)} aria-label={`Запустить ${agent.name}`}><Play size={13} fill="currentColor" />{!compact && 'Старт'}</Button>
      )}
      <Button size="sm" variant="secondary" className="px-2.5" onClick={() => nav(`/agents/${agent.id}?tab=settings`)} aria-label="Настройки агента"><Gear size={14} /></Button>
      <Button size="sm" variant="secondary" onClick={() => nav(`/agents/${agent.id}`)}>Открыть<ArrowUpRight size={14} /></Button>
    </div>
  )
}

export default function AgentCard({ agent, list, index = 0 }: { agent: Agent; list?: boolean; index?: number }) {
  const nav = useNavigate()
  const h = HUE[agent.hue]
  const running = agent.status === 'running'
  const open = () => nav(`/agents/${agent.id}`)
  if (list) {
    return (
      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 10) * 0.03 }}>
        <Card hover onClick={open} className="cursor-pointer p-4">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
            <div className="flex min-w-0 flex-1 basis-60 items-center gap-3">
              <AgentIcon agent={agent} size={40} />
              <div className="min-w-0"><p className="truncate font-medium">{agent.name}</p><p className="truncate text-xs text-muted">{agent.description}</p></div>
            </div>
            <StatusBadge status={agent.status} />
            <span className="w-36 truncate text-sm text-muted">{agent.model}</span>
            <span className="w-24 text-sm"><span className="font-medium">{fmtNum(agent.tasksCompleted)}</span> <span className="text-muted">задач</span></span>
            <span className="w-28 text-sm text-muted">{ago(agent.lastActive)}</span>
            <AgentControls agent={agent} compact />
          </div>
        </Card>
      </motion.div>
    )
  }
  return (
    <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 10) * 0.04, duration: 0.3 }} className="h-full">
      <Card hover onClick={open} className={cn('relative flex h-full cursor-pointer flex-col overflow-hidden p-5', running && 'border-ok/20')}>
        {running && <span className="pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-ok/10 blur-2xl" />}
        <div className="flex items-start justify-between gap-3">
          <AgentIcon agent={agent} size={44} />
          <StatusBadge status={agent.status} />
        </div>
        <h3 className="mt-4 truncate text-[15px] font-semibold">{agent.name}</h3>
        <p className="mt-1 line-clamp-2 min-h-[2.5rem] text-[13px] leading-5 text-muted">{agent.description}</p>
        <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
          <div className="rounded-lg bg-raised/70 p-2.5"><p className="text-muted">Модель</p><p className={cn('mt-0.5 truncate font-medium', h.text)}>{agent.model}</p></div>
          <div className="rounded-lg bg-raised/70 p-2.5"><p className="text-muted">{agent.live ? 'Обработано' : 'Задач'}</p><p className="mt-0.5 font-medium">{fmtNum(agent.tasksCompleted)}{agent.live && agent.backlog ? <span className="ml-1 font-normal text-muted">+{agent.backlog} в очереди</span> : null}</p></div>
        </div>
        <div className="mt-3 flex items-center gap-4 text-xs text-muted">
          <span className="flex items-center gap-1"><Cpu size={13} />{agent.cpu}%</span>
          <span className="flex items-center gap-1"><MemoryStick size={13} />{agent.mem} МБ</span>
          <span className="ml-auto">{ago(agent.lastActive)}</span>
        </div>
        <div className="mt-4 border-t pt-4"><AgentControls agent={agent} /></div>
        {agent.live && <span className="absolute right-3 top-[70px] text-[10px] font-medium uppercase tracking-wider text-ok/80">live</span>}
      </Card>
    </motion.div>
  )
}
