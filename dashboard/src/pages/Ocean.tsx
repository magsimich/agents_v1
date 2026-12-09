import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Activity, BarChart3, Bot, Check, ChevronRight, Layers, LayoutGrid, Link2, ListChecks, Play, Plus, RotateCcw, Settings as Gear, Sparkles, Square, Users, X,
} from 'lucide-react'
import { useStore } from '../store/store'
import { computeLayout, linkPoints, OceanEngine, PORT_DY, type Mood, type SceneAgent } from '../components/ocean/engine'
import { HUE_COLOR } from '../components/ocean/sprites'
import { funnelAllowed, funnelEdges, groupOf, isFunnelKey, mergeFunnel, sameEdges } from '../lib/pipeline'
import { getPipeline, resetPipeline, setPipeline } from '../lib/pipelineApi'
import { getSummary } from '../lib/cardsApi'
import { skillAction } from '../lib/skillsApi'
import { useAuth } from '../lib/auth'
import { ago, STATUS_LABEL } from '../lib/utils'
import type { Agent } from '../types'

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))

/** «Агент 2 · Подходит ли мне» → заголовок «Агент 2», подпись — вторая часть. */
const splitName = (n: string) => {
  const [a, b] = n.split('·').map(s => s.trim())
  return { title: a || n, role: b || '' }
}

const HUB: { to: string; icon: typeof Bot; title: string; desc: string }[] = [
  { to: '/skills', icon: Sparkles, title: 'Скиллы', desc: 'Свои умения агентов: читают сайты и API, создают документы' },
  { to: '/cards', icon: Layers, title: 'Хранилище идей', desc: 'Карточки из Telegram: свайп влево — глубокий анализ, вправо — архив' },
  { to: '/overview', icon: LayoutGrid, title: 'Обзор', desc: 'Метрики, график активности, лента событий' },
  { to: '/agents', icon: Bot, title: 'Агенты', desc: 'Список, поиск, запуск и остановка, импорт' },
  { to: '/tasks', icon: ListChecks, title: 'Задачи', desc: 'Очередь, статусы, перезапуск, создание' },
  { to: '/activity', icon: Activity, title: 'Активность', desc: 'Таймлайн событий за всё время' },
  { to: '/analytics', icon: BarChart3, title: 'Аналитика', desc: 'Графики по токенам, времени и ошибкам' },
  { to: '/workspace', icon: Users, title: 'Рабочее место', desc: 'Участники, хранилище, источники' },
  { to: '/settings', icon: Gear, title: 'Параметры', desc: 'Тема, модели, API-ключи, уведомления, безопасность' },
]

export default function Ocean() {
  const { agents, tasks, events, live, settings, loading, links, positions, startAgent, stopAgent, setLinks, moveAgent, resetScene, updateSettings } = useStore()
  const nav = useNavigate()
  const auth = useAuth()
  const wrap = useRef<HTMLDivElement>(null)
  const cvs = useRef<HTMLCanvasElement>(null)
  const eng = useRef<OceanEngine | null>(null)
  const [dim, setDim] = useState({ vw: 0, vh: 0 })
  const [sel, setSel] = useState<string | null>(null)
  const [hub, setHub] = useState(false)
  const [stats, setStats] = useState({ inFlight: 0, total: 0 })
  const [fresh, setFresh] = useState(0)          // новых карточек в хранилище
  const [edit, setEdit] = useState(false)        // режим редактирования связей
  const [drag, setDrag] = useState<{ from: string; x: number; y: number; over: string | null } | null>(null)
  const dragRef = useRef(drag)                // то же значение, но читается сразу: события указателя приходят быстрее перерисовки
  const setDragBoth = (v: typeof drag) => { dragRef.current = v; setDrag(v) }
  const [pick, setPick] = useState<string | null>(null)   // агент, выбранный касанием как «откуда»
  const [note, setNote] = useState<string | null>(null)
  const [moving, setMoving] = useState<{ id: string; x: number; y: number } | null>(null)   // агент, которого сейчас двигают
  const movingRef = useRef<{ id: string; x: number; y: number } | null>(null)
  const suppressClick = useRef(false)         // после перетаскивания «клик» по агенту не должен открывать карточку

  /* размер экрана → масштаб пикселя */
  useLayoutEffect(() => {
    const el = wrap.current
    if (!el) return
    const read = () => setDim({ vw: el.clientWidth, vh: el.clientHeight })
    read()
    const ro = new ResizeObserver(read)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const { vw, vh } = dim
  const portrait = vw < vh * 0.85
  const scale = portrait ? clamp(Math.round(vw / 130), 2, 4) : clamp(Math.round(Math.min(vw / 360, vh / 210)), 2, 5)
  const W = Math.max(1, Math.ceil(vw / scale)), H = Math.max(1, Math.ceil(vh / scale))
  const orient: 'l' | 'p' = portrait ? 'p' : 'l'
  /** Агента нельзя вынести за экран или под шапку. Координаты целые: сцена пиксельная. */
  const clampPos = (x: number, y: number) => ({ x: Math.round(clamp(x, 16, W - 16)), y: Math.round(clamp(y, 36, H - 14)) })

  /* движок */
  useEffect(() => {
    const e = new OceanEngine(cvs.current!)
    eng.current = e
    e.start()
    const t = setInterval(() => setStats({ inFlight: e.stats.inFlight, total: e.stats.total }), 400)
    return () => { clearInterval(t); e.stop(); eng.current = null }
  }, [])

  useEffect(() => {
    let dead = false
    const pull = () => getSummary().then(x => { if (!dead) setFresh(x.inbox) }).catch(() => { if (!dead) setFresh(0) })
    pull()
    const t = setInterval(pull, 8000)
    return () => { dead = true; clearInterval(t) }
  }, [])

  const savedPos = positions?.[orient]
  const layout = useMemo(() => {
    const base = computeLayout(agents.map(a => ({ id: a.id, real: a.real, skill: !!a.real?.startsWith('skill:'), after: a.skillAfter })), W, H, links)
    const pos = { ...base.pos }
    for (const a of agents) {                       // расстановка пользователя важнее автоматической
      const s = savedPos?.[a.id]
      if (s && pos[a.id]) pos[a.id] = clampPos(s.x * W, s.y * H)
    }
    if (moving && pos[moving.id]) pos[moving.id] = { x: moving.x, y: moving.y }
    return { ...base, pos }
  }, [agents.map(a => a.id + (a.real ?? '') + (a.skillAfter ?? '')).join('|'), W, H, JSON.stringify(links ?? null), JSON.stringify(savedPos ?? null), moving?.id, moving?.x, moving?.y]) // eslint-disable-line react-hooks/exhaustive-deps

  /** Перетаскивание самого агента: слушатели на window (работает мышью и пальцем). Короткое нажатие остаётся кликом. */
  const startMove = (id: string, cx: number, cy: number) => {
    const p0 = layout.pos[id]
    if (!p0) return
    const offX = cx / scale - p0.x, offY = cy / scale - p0.y
    let moved = false
    const move = (ev: PointerEvent) => {
      if (!moved && Math.hypot(ev.clientX - cx, ev.clientY - cy) < 6) return
      moved = true
      const q = { id, ...clampPos(ev.clientX / scale - offX, ev.clientY / scale - offY) }
      movingRef.current = q
      setMoving(q)
    }
    const end = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', end)
      window.removeEventListener('pointercancel', end)
      if (!moved) return
      const q = movingRef.current
      movingRef.current = null
      setMoving(null)
      if (q) moveAgent(orient, id, q.x / W, q.y / H)
      suppressClick.current = true
      setTimeout(() => { suppressClick.current = false }, 0)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', end)
    window.addEventListener('pointercancel', end)
  }

  /* ───── редактор связей ───── */
  useEffect(() => { if (!note) return; const t = setTimeout(() => setNote(null), 2600); return () => clearTimeout(t) }, [note])
  useEffect(() => { if (!edit) { setDragBoth(null); setPick(null) } }, [edit])
  const nameOf = (id: string) => splitName(agents.find(a => a.id === id)?.name ?? '').title

  const realOf = (id: string) => agents.find(a => a.id === id)?.real
  const isFunnelLink = (from: string, to: string) => isFunnelKey(realOf(from)) && isFunnelKey(realOf(to))
  /** Связь между этапами воронки меняет работу агента: отправляем схему на сервер, он применит её в следующем цикле. */
  const pushFunnel = (next: { from: string; to: string }[], what: string) => {
    setPipeline(funnelEdges(agents, next))
      .then(() => setNote(`${what}. Агент применит схему в следующем цикле`))
      .catch(e => setNote(`${what} только на сцене: агент не получил схему (${e?.message ?? 'нет связи'})`))
  }
  const connect = (from: string, to: string) => {
    if (from === to) return
    if (layout.links.some(l => l.from === from && l.to === to)) { setNote('Такая связь уже есть'); return }
    if (isFunnelLink(from, to) && !funnelAllowed(realOf(from)!, realOf(to)!)) {
      setNote('Так нельзя: в воронке данные идут только вперёд (Сборщик → Агент 1 → Агент 2 → Агент 3 → Курьер)')
      return
    }
    const next = [...layout.links, { from, to }]
    setLinks(next)
    if (isFunnelLink(from, to)) pushFunnel(next, `Связь ${nameOf(from)} → ${nameOf(to)}`)
    else setNote(`Связь: ${nameOf(from)} → ${nameOf(to)} (только на сцене)`)
  }
  const unlink = (from: string, to: string) => {
    const next = layout.links.filter(l => !(l.from === from && l.to === to))
    setLinks(next)
    if (isFunnelLink(from, to)) pushFunnel(next, `Связь удалена: ${nameOf(from)} → ${nameOf(to)}`)
    else setNote(`Связь удалена: ${nameOf(from)} → ${nameOf(to)}`)
  }
  /** При открытии сцены схема воронки берётся у агента: он главный, на сайте только показываем. */
  const syncedOnce = useRef(false)
  useEffect(() => {
    if (syncedOnce.current || !agents.some(a => a.real === 'collector')) return
    syncedOnce.current = true
    getPipeline().then(p => {
      const current = funnelEdges(agents, layout.links)
      if (!sameEdges(current, p.links)) setLinks(mergeFunnel(agents, layout.links, p.links))
    }).catch(() => { /* демо-режим или агент недоступен: остаётся локальная схема */ })
  }, [agents.length]) // eslint-disable-line react-hooks/exhaustive-deps
  /** Какой агент под точкой экрана (по области нажатия вокруг спрайта). */
  const agentAt = (px: number, py: number, skip?: string) =>
    agents.find(a => {
      const p = layout.pos[a.id]
      return p && a.id !== skip && Math.abs(px - p.x * scale) <= 20 * scale && py >= (p.y - 28) * scale && py <= (p.y + 10) * scale
    })?.id ?? null
  /** Перетаскивание связи: слушаем window, поэтому работает и мышью, и пальцем, даже если указатель ушёл с кружка. */
  const startDrag = (from: string, x0: number, y0: number) => {
    const p0 = layout.pos[from]
    if (!p0) return
    setDragBoth({ from, x: x0, y: y0, over: null })
    const move = (ev: PointerEvent) => setDragBoth({ from, x: ev.clientX, y: ev.clientY, over: agentAt(ev.clientX, ev.clientY, from) })
    const finish = (ev: PointerEvent) => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', finish)
      window.removeEventListener('pointercancel', cancel)
      const target = ev.type === 'pointerup' ? agentAt(ev.clientX, ev.clientY, from) : null
      const moved = Math.hypot(ev.clientX - p0.x * scale, ev.clientY - (p0.y - PORT_DY) * scale) > 18
      setDragBoth(null)
      if (target) { connect(from, target); setPick(null) } else if (!moved && ev.type === 'pointerup') setPick(x => (x === from ? null : from))
    }
    const cancel = (ev: PointerEvent) => finish(ev)
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', finish)
    window.addEventListener('pointercancel', cancel)
  }
  const linkMids = useMemo(() => layout.links.map(l => {
    const A = layout.pos[l.from], B = layout.pos[l.to]
    if (!A || !B) return null
    const pts = linkPoints(A, B, layout.w)
    const m = pts[Math.floor(pts.length / 2)]
    return { ...l, x: m[0], y: m[1] }
  }).filter(Boolean) as { from: string; to: string; x: number; y: number }[], [layout])
  useEffect(() => { if (eng.current) eng.current.hover = drag?.over ?? null }, [drag?.over])
  useEffect(() => {
    if (!vw) return
    eng.current?.resize(W, H)
    eng.current?.setLayout(layout)
  }, [layout, W, H, vw])

  /* состояние агентов → сцена */
  const taskOf = useMemo(() => {
    const m: Record<string, string> = {}
    for (const t of tasks) if (t.status === 'running' && !m[t.agentId]) m[t.agentId] = t.id
    return m
  }, [tasks])
  const moods = useMemo(() => {
    const m: Record<string, Mood> = {}
    for (const a of agents) {
      const liveReal = !!(live?.ok && a.real)
      m[a.id] = a.status === 'error' ? 'error'
        : a.status === 'offline' || a.status === 'paused' ? 'sleep'
        : a.status === 'running' && (liveReal || taskOf[a.id]) ? 'work' : 'idle'
    }
    return m
  }, [agents, taskOf, live])
  useEffect(() => {
    const list: SceneAgent[] = agents.map(a => {
      const t = tasks.find(x => x.id === taskOf[a.id])
      return { id: a.id, color: HUE_COLOR[a.hue] ?? HUE_COLOR.blue, mood: moods[a.id], done: a.tasksCompleted, backlog: a.backlog ?? 0, progress: t?.progress ?? 55 }
    })
    eng.current?.sync(list)
  }, [agents, tasks, taskOf, moods])

  useEffect(() => { if (eng.current) eng.current.selected = sel }, [sel])
  useEffect(() => { if (eng.current) eng.current.reduced = !settings.animations }, [settings.animations])
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') { setSel(null); setHub(false); setEdit(false) } }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [])

  const working = agents.filter(a => moods[a.id] === 'work').length
  const selAgent = agents.find(a => a.id === sel)

  return (
    <div ref={wrap} className="fixed inset-0 overflow-hidden bg-[#0a0830] select-none"
      onClick={e => { if (e.target === e.currentTarget || (e.target as HTMLElement).tagName === 'CANVAS') setSel(null) }}>
      <canvas ref={cvs} aria-label="Подводная сцена: агенты и потоки данных между ними" role="img"
        style={{ width: W * scale, height: H * scale, imageRendering: 'pixelated', position: 'absolute', left: 0, top: 0 }} />

      {/* подписи и области нажатия */}
      {vw > 0 && agents.map(a => {
        const p = layout.pos[a.id]
        if (!p) return null
        const { title } = splitName(a.name)
        const mood = moods[a.id]
        const task = tasks.find(t => t.id === taskOf[a.id])
        const sub = mood === 'work' ? (!a.live && task?.name ? task.name : 'в работе') : mood === 'error' ? 'сбой' : mood === 'sleep' ? 'спит'
          : (a.backlog ?? 0) > 0 ? `очередь ${a.backlog}` : 'ожидает'
        const col = HUE_COLOR[a.hue] ?? '#fff'
        return (
          <div key={a.id}>
            <button aria-label={`${a.name}: ${STATUS_LABEL[a.status]}`} title="Нажмите, чтобы открыть. Потяните, чтобы переставить"
              onPointerDown={e => { if (e.button === 0) startMove(a.id, e.clientX, e.clientY) }}
              onClick={() => {
                if (suppressClick.current) return
                if (!edit) return setSel(s => (s === a.id ? null : a.id))
                if (pick && pick !== a.id) { connect(pick, a.id); setPick(null) } else setPick(p => (p === a.id ? null : a.id))
              }}
              onMouseEnter={() => { if (eng.current) eng.current.hover = a.id }} onMouseLeave={() => { if (eng.current && !drag) eng.current.hover = null }}
              className="absolute cursor-grab rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-white/70 active:cursor-grabbing"
              style={{ left: p.x * scale, top: (p.y - 27) * scale, width: 36 * scale, height: 36 * scale, transform: 'translateX(-50%)', touchAction: 'none' }} />
            {edit && (
              <button aria-label={`Потянуть связь от ${a.name}`} title="Потяните к другому агенту"
                onPointerDown={e => { e.preventDefault(); e.stopPropagation(); startDrag(a.id, e.clientX, e.clientY) }}
                className={`absolute z-10 grid h-8 w-8 -translate-x-1/2 -translate-y-1/2 cursor-crosshair place-items-center rounded-full border-2 transition ${pick === a.id || drag?.from === a.id ? 'scale-125 border-white bg-white/30' : 'animate-pulse border-cyan-200/80 bg-cyan-300/15 hover:bg-cyan-300/40'}`}
                style={{ left: p.x * scale, top: (p.y - PORT_DY) * scale, touchAction: 'none' }}>
                <i className="h-2 w-2 rounded-full bg-white" />
              </button>
            )}
            <div className="pointer-events-none absolute text-center" style={{ left: p.x * scale, top: (p.y + 7) * scale, transform: 'translateX(-50%)', width: 150 }}>
              <div className="px-font truncate text-[8px] leading-tight sm:text-[9px]" style={{ color: col, textShadow: '0 0 6px rgba(0,0,0,.9), 1px 1px 0 #0a0830' }}>{title}</div>
              <div className="vt truncate text-[14px] leading-none text-white/80 sm:text-[15px]" style={{ textShadow: '0 0 4px rgba(0,0,0,.95), 1px 1px 0 #0a0830' }}>{sub}</div>
            </div>
          </div>
        )
      })}

      {edit && linkMids.map(m => (
        <button key={`${m.from}>${m.to}`} onClick={() => unlink(m.from, m.to)} aria-label={`Удалить связь ${nameOf(m.from)} → ${nameOf(m.to)}`} title="Удалить связь"
          className="absolute z-10 grid h-6 w-6 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border border-rose-300/70 bg-[#1a0a3a]/90 text-rose-200 transition hover:scale-125 hover:bg-rose-500 hover:text-white"
          style={{ left: m.x * scale, top: m.y * scale }}>
          <X size={13} strokeWidth={3} />
        </button>
      ))}
      {drag && layout.pos[drag.from] && (
        <svg className="pointer-events-none absolute inset-0 z-10" width={vw} height={vh} aria-hidden>
          <line x1={layout.pos[drag.from].x * scale} y1={(layout.pos[drag.from].y - PORT_DY) * scale} x2={drag.x} y2={drag.y}
            stroke={drag.over ? '#7dffe9' : '#ffffff'} strokeWidth={3} strokeDasharray="7 6" strokeLinecap="round" opacity={0.9} />
          <circle cx={drag.x} cy={drag.y} r={7} fill={drag.over ? '#7dffe9' : '#fff'} opacity={0.9} />
        </svg>
      )}

      {/* шапка */}
      <div className="pointer-events-none absolute left-3 right-3 top-3 flex items-start justify-between gap-3 sm:left-5 sm:right-5 sm:top-5">
        <div className="min-w-0">
          <h1 className="px-font text-[13px] leading-none tracking-wider text-white sm:text-[16px]" style={{ textShadow: '0 0 12px rgb(120 200 255 / .8), 2px 2px 0 #1a1060' }}>NEXUS</h1>
          <p className="vt mt-1.5 text-[16px] leading-none text-cyan-200/80 sm:text-[18px]">тихий океан агентов</p>
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            <span className="px-chip"><i className={`h-1.5 w-1.5 ${live?.ok ? 'bg-emerald-300' : 'bg-amber-300'}`} />{live?.ok ? 'живые данные' : 'демо'}</span>
            <span className="px-chip">в работе <b>{working}</b>/{agents.length}</span>
            <span className="px-chip"><span className="sm:hidden">в пути</span><span className="hidden sm:inline">пакетов в пути</span> <b>{stats.inFlight}</b></span>
            <span className="px-chip hidden sm:inline-flex">передано <b>{stats.total}</b></span>
            {live?.ok && live.alive === false && (
              <span className="px-chip !border-rose-300/70 !text-rose-100" role="alert">
                <i className="h-1.5 w-1.5 bg-rose-400" />агент не отвечает{live.heartbeatAge != null ? ` ${Math.round(live.heartbeatAge / 60)} мин` : ''}
              </span>
            )}
          </div>
        </div>
        <div className="pointer-events-auto flex shrink-0 gap-2">
          <button onClick={() => nav('/cards')} aria-label={`Хранилище идей${fresh ? `, новых: ${fresh}` : ''}`} title="Хранилище идей"
            className="px-box relative grid h-10 w-10 place-items-center text-cyan-100 transition hover:text-white hover:brightness-125 sm:h-11 sm:w-11">
            <Layers size={19} strokeWidth={2.2} />
            {fresh > 0 && (
              <span className="px-font absolute -right-2 -top-2 grid min-w-5 place-items-center bg-fuchsia-500 px-1 py-1 text-[8px] leading-none text-white shadow-[0_0_10px_rgb(217_70_239/.8)]">{fresh}</span>
            )}
          </button>
          <button onClick={() => { setSel(null); setEdit(v => !v) }} aria-label="Изменить связи между агентами" aria-pressed={edit} title="Связи между агентами"
            className={`px-box grid h-10 w-10 place-items-center transition hover:brightness-125 sm:h-11 sm:w-11 ${edit ? 'text-white !bg-fuchsia-600/60' : 'text-cyan-100 hover:text-white'}`}>
            <Link2 size={19} strokeWidth={2.2} />
          </button>
          <button onClick={() => { setSel(null); setHub(true) }} aria-label="Настройки" title="Настройки"
            className="px-box grid h-10 w-10 shrink-0 place-items-center text-cyan-100 transition hover:text-white hover:brightness-125 sm:h-11 sm:w-11">
            <Gear size={19} strokeWidth={2.2} />
          </button>
        </div>
      </div>

      {edit && (
        <div role="region" aria-label="Редактирование связей" className="px-box absolute bottom-4 left-1/2 z-20 flex w-[min(94vw,640px)] -translate-x-1/2 flex-col gap-2 p-3 sm:flex-row sm:items-center sm:gap-4">
          <p className="vt min-w-0 flex-1 text-[17px] leading-tight text-cyan-50">
            Потяните кружок над агентом к другому агенту: данные пойдут в эту сторону. Крестик на нити удаляет связь. Самих агентов можно переставлять (потяните за агента) и вне этого режима.
            <span className="block text-white/50">Связи между Сборщиком, Агентами 1-3 и Курьером управляют настоящей воронкой (агент применит их в следующем цикле): без связи этап не работает, идея может идти в обход агента 2 или сразу к Курьеру. Нити к скиллам и помощникам только рисуются.</span>
          </p>
          <div className="flex shrink-0 gap-2">
            <button onClick={() => { resetScene(); resetPipeline().then(() => setNote('Расстановка и связи сброшены, воронка снова стандартная')).catch(() => setNote('Сброшено на сцене; агент не получил сброс')) }} disabled={!links && !positions}
              className="flex items-center gap-1.5 border border-white/20 bg-white/[.06] px-3 py-2 text-[13px] text-white transition hover:bg-white/15 disabled:opacity-35">
              <RotateCcw size={13} />Сбросить
            </button>
            <button onClick={() => setEdit(false)} className="flex items-center gap-1.5 border border-cyan-300/50 bg-cyan-300/10 px-3 py-2 text-[13px] text-cyan-50 transition hover:bg-cyan-300/20">
              <Check size={14} />Готово
            </button>
          </div>
        </div>
      )}
      <AnimatePresence>
        {note && (
          <motion.div key={note} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} role="status"
            className="px-box vt pointer-events-none absolute left-1/2 top-20 z-20 -translate-x-1/2 px-4 py-2 text-[18px] leading-tight text-cyan-100">
            {note}
          </motion.div>
        )}
      </AnimatePresence>

      {/* лента событий */}
      <div className={`pointer-events-none absolute bottom-3 left-3 right-3 space-y-0.5 sm:bottom-5 sm:left-5 sm:right-auto sm:w-[460px] ${edit ? "invisible" : ""}`} aria-live="polite">
        {events.slice(0, 4).map((ev, i) => (
          <div key={ev.id} className={`vt flex items-baseline gap-2 text-[15px] leading-tight text-cyan-50 sm:text-[16px] ${i > 1 ? 'hidden sm:flex' : ''}`}
            style={{ opacity: 1 - i * 0.22, textShadow: '0 0 4px rgba(0,0,0,.95), 1px 1px 0 #0a0830' }}>
            <i className={`inline-block h-1.5 w-1.5 shrink-0 ${ev.type === 'task_failed' || ev.type === 'error' ? 'bg-rose-400' : ev.type === 'task_completed' ? 'bg-emerald-300' : 'bg-cyan-300'}`} />
            <span className="truncate">{ev.text}</span>
            <span className="shrink-0 text-white/45">{ago(ev.ts)}</span>
          </div>
        ))}
      </div>

      {/* карточка агента */}
      <AnimatePresence>
        {selAgent && layout.pos[selAgent.id] && (
          <AgentCard key={selAgent.id} agent={selAgent} mood={moods[selAgent.id]} taskId={taskOf[selAgent.id]}
            anchor={{ x: layout.pos[selAgent.id].x * scale, y: layout.pos[selAgent.id].y * scale, vw, vh }}
            onClose={() => setSel(null)}
            skill={selAgent.real?.startsWith('skill:') ?? false}
            onToggle={() => {
              if (selAgent.real?.startsWith('skill:')) {
                skillAction(selAgent.real.slice(6), 'run').then(() => setNote('Запуск скилла поставлен в очередь')).catch(() => setNote('Не удалось запустить скилл'))
                return
              }
              return selAgent.status === 'running' ? stopAgent(selAgent.id) : startAgent(selAgent.id)
            }}
            onStopAll={() => stopAgent(selAgent.id, true)}
            onOpen={() => nav(selAgent.real?.startsWith('skill:') ? '/skills' : `/agents/${selAgent.id}`)} />
        )}
      </AnimatePresence>

      {/* «Настройки»: сюда спрятан весь функционал панели */}
      <AnimatePresence>
        {hub && (
          <motion.div className="absolute inset-0 z-30" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-[#05031a]/55 backdrop-blur-[2px]" onClick={() => setHub(false)} />
            <motion.aside role="dialog" aria-label="Настройки" className="px-box absolute inset-y-0 right-0 flex w-full max-w-[400px] flex-col !shadow-none"
              style={{ borderRadius: 0 }} initial={{ x: 60, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 60, opacity: 0 }} transition={{ duration: 0.22 }}>
              <div className="flex items-start justify-between p-5 pb-3">
                <div>
                  <h2 className="px-font text-[12px] text-white">НАСТРОЙКИ</h2>
                  <p className="vt mt-1.5 text-[17px] leading-tight text-cyan-100/70">Весь функционал панели управления — здесь</p>
                </div>
                <button onClick={() => setHub(false)} aria-label="Закрыть" className="grid h-8 w-8 place-items-center text-cyan-100/80 hover:text-white"><X size={18} /></button>
              </div>
              <nav className="flex-1 space-y-1.5 overflow-y-auto px-4 pb-4">
                {HUB.map(it => (
                  <button key={it.to} onClick={() => nav(it.to)} className="group flex w-full items-center gap-3 border border-white/10 bg-white/[.04] p-3 text-left transition hover:border-cyan-300/50 hover:bg-cyan-300/10">
                    <span className="grid h-9 w-9 shrink-0 place-items-center bg-gradient-to-br from-fuchsia-500/40 to-cyan-400/40 text-white"><it.icon size={17} /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-medium text-white">{it.title}</span>
                      <span className="vt block text-[15px] leading-tight text-cyan-100/65">{it.desc}</span>
                    </span>
                    <ChevronRight size={16} className="text-white/40 transition group-hover:translate-x-0.5 group-hover:text-white" />
                  </button>
                ))}
                <button onClick={() => nav('/agents/new')} className="flex w-full items-center justify-center gap-2 border border-dashed border-cyan-300/40 p-3 text-sm text-cyan-100 transition hover:bg-cyan-300/10">
                  <Plus size={16} />Создать агента
                </button>
              </nav>
              {auth.required && (
                <div className="border-t border-white/10 px-4 pt-3">
                  <button onClick={auth.logout} className="w-full border border-white/20 bg-white/[.06] py-2 text-sm text-white/85 transition hover:bg-white/15">Выйти</button>
                </div>
              )}
              <div className="border-t border-white/10 p-4">
                <label className="flex cursor-pointer items-center justify-between gap-3">
                  <span>
                    <span className="block text-sm text-white">Анимация океана</span>
                    <span className="vt block text-[15px] text-cyan-100/65">выключите, чтобы сцена замерла</span>
                  </span>
                  <input type="checkbox" role="switch" checked={settings.animations} onChange={e => updateSettings({ animations: e.target.checked })} className="h-5 w-5 accent-cyan-300" />
                </label>
              </div>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>

      {loading && (
        <div className="px-font pointer-events-none absolute inset-0 grid place-items-center bg-[#0a0830] text-[10px] text-cyan-200/80 animate-pulse" style={{ animationDuration: '1.2s' }}>
          погружение…
        </div>
      )}
    </div>
  )
}

/* ───────── карточка выбранного агента ───────── */
function AgentCard({ agent, mood, taskId, skill, anchor, onClose, onToggle, onStopAll, onOpen }: {
  agent: Agent; mood: Mood; taskId?: string; skill?: boolean
  anchor: { x: number; y: number; vw: number; vh: number }; onClose: () => void; onToggle: () => void; onStopAll: () => void; onOpen: () => void
}) {
  const { tasks, agents, links } = useStore()
  const chain = groupOf(agents, agent.id, links).length
  const task = agent.live ? undefined : tasks.find(t => t.id === taskId)
  const { title, role } = splitName(agent.name)
  const col = HUE_COLOR[agent.hue]
  const mobile = anchor.vw < 640
  const left = anchor.x < anchor.vw / 2 ? anchor.x + 46 : anchor.x - 46 - 290
  const style = mobile ? { left: 12, right: 12, bottom: 56 }
    : { left: clamp(left, 12, anchor.vw - 302), top: clamp(anchor.y - 110, 76, Math.max(76, anchor.vh - 330)), width: 290 }
  return (
    <motion.div role="dialog" aria-label={agent.name} className="px-box absolute z-20 p-4" style={style}
      initial={{ opacity: 0, y: 8, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 6 }} transition={{ duration: 0.15 }}
      onClick={e => e.stopPropagation()}>
      <button onClick={onClose} aria-label="Закрыть" className="absolute right-2.5 top-2.5 text-white/50 hover:text-white"><X size={15} /></button>
      <div className="flex items-center gap-2">
        <i className="h-2.5 w-2.5" style={{ background: col, boxShadow: `0 0 8px ${col}` }} />
        <h3 className="px-font text-[10px] leading-tight" style={{ color: col }}>{title}</h3>
      </div>
      {role && <p className="vt mt-1 text-[17px] leading-tight text-white/85">{role}</p>}
      <p className="vt mt-0.5 text-[15px] leading-tight text-cyan-100/60">{agent.model}</p>

      <div className="mt-3 border-t border-white/10 pt-3">
        <p className="vt text-[16px] leading-tight text-white/90">
          {STATUS_LABEL[agent.status]}{mood === 'work' && task ? ` · ${task.name}` : mood === 'work' ? ' · обрабатывает данные' : mood === 'idle' && agent.status === 'running' ? ' · ждёт задачу' : ''}
        </p>
        {mood === 'work' && task && (
          <div className="mt-2 h-1.5 w-full bg-white/10"><div className="h-full transition-all" style={{ width: `${task.progress}%`, background: col }} /></div>
        )}
        <div className="vt mt-2.5 grid grid-cols-3 gap-2 text-[15px] leading-tight text-cyan-100/70">
          <span>задач<br /><b className="text-white">{agent.tasksCompleted}</b></span>
          <span>{agent.live ? 'очередь' : 'нагрузка'}<br /><b className="text-white">{agent.live ? agent.backlog ?? 0 : `${agent.cpu}%`}</b></span>
          <span>активен<br /><b className="text-white">{ago(agent.lastActive)}</b></span>
        </div>
      </div>

      {chain > 1 && !skill && (
        <p className="vt mt-2.5 text-[15px] leading-tight text-cyan-100/60">
          {agent.status === 'running'
            ? <>Работает в цепочке из {chain} агентов. <button onClick={onStopAll} className="text-cyan-200 underline decoration-dotted hover:text-white">Остановить всю цепочку</button></>
            : `Запуск поднимет всю цепочку: ещё ${chain - 1} агента, нужных для работы.`}
        </p>
      )}
      <div className="mt-3 flex gap-2">
        <button onClick={onToggle} className="flex flex-1 items-center justify-center gap-1.5 border border-white/20 bg-white/[.06] py-2 text-[13px] text-white transition hover:bg-white/15">
          {skill ? <><Play size={13} />Запустить сейчас</>
            : agent.status === 'running' ? <><Square size={13} />Остановить</>
            : <><Play size={13} />{chain > 1 ? `Запустить все (${chain})` : 'Запустить'}</>}
        </button>
        <button onClick={onOpen} className="flex flex-1 items-center justify-center gap-1.5 border border-cyan-300/50 bg-cyan-300/10 py-2 text-[13px] text-cyan-50 transition hover:bg-cyan-300/20">
          {skill ? 'Скиллы' : 'Подробнее'}<ChevronRight size={13} />
        </button>
      </div>
    </motion.div>
  )
}
