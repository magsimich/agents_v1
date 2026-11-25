import { useCallback, useEffect, useRef, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { animate, AnimatePresence, motion, useMotionValue, useTransform } from 'framer-motion'
import { Archive, ArrowLeft, Inbox, Loader2, Microscope, RotateCcw, Undo2, X } from 'lucide-react'
import OceanBackdrop from '../components/ocean/OceanBackdrop'
import { Chip, IdeaBody, IdeaHeader, PlanView, Section, pc } from '../components/cards/IdeaBody'
import { ago } from '../lib/utils'
import { ApiError, cardAction, getCards, getSummary, type Card, type CardAction, type Stack, type Summary } from '../lib/cardsApi'

const TABS: { id: Stack; label: string; icon: typeof Inbox }[] = [
  { id: 'inbox', label: 'Новые', icon: Inbox },
  { id: 'deep', label: 'Анализ', icon: Microscope },
  { id: 'archive', label: 'Архив', icon: Archive },
]
const THRESHOLD = 110

type Dir = 'left' | 'right'

/* ───────── карточка, которую смахивают ───────── */
function SwipeCard({ card, fly, onSwipe }: { card: Card; fly: Dir | null; onSwipe: (c: Card, d: Dir) => void }) {
  const x = useMotionValue(0)
  const rotate = useTransform(x, [-320, 0, 320], [-10, 0, 10])
  const leftStamp = useTransform(x, [-150, -30], [1, 0])    // тянем влево: «глубокий анализ»
  const rightStamp = useTransform(x, [30, 150], [0, 1])     // вправо: «в архив»
  const gone = useRef(false)

  const commit = useCallback((dir: Dir) => {
    if (gone.current) return
    gone.current = true
    animate(x, (dir === 'left' ? -1 : 1) * window.innerWidth * 1.1, { duration: 0.22, ease: 'easeIn' }).then(() => onSwipe(card, dir))
  }, [x, card, onSwipe])

  useEffect(() => { if (fly) commit(fly) }, [fly, commit])

  return (
    <motion.div
      drag="x" dragElastic={0.85} dragMomentum={false} style={{ x, rotate, touchAction: 'pan-y' }}
      onDragEnd={(_, info) => {
        if (info.offset.x < -THRESHOLD || info.velocity.x < -650) commit('left')
        else if (info.offset.x > THRESHOLD || info.velocity.x > 650) commit('right')
        else animate(x, 0, { type: 'spring', stiffness: 420, damping: 32 })
      }}
      className="px-box absolute inset-0 flex cursor-grab flex-col overflow-hidden active:cursor-grabbing" initial={{ scale: 0.96, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.18 }}>
      <motion.div style={{ opacity: leftStamp }} className="px-font pointer-events-none absolute right-4 top-4 z-10 rotate-6 border-2 border-cyan-300 bg-cyan-300/10 px-2.5 py-1.5 text-[10px] text-cyan-200">
        ГЛУБОКИЙ АНАЛИЗ
      </motion.div>
      <motion.div style={{ opacity: rightStamp }} className="px-font pointer-events-none absolute left-4 top-4 z-10 -rotate-6 border-2 border-fuchsia-300 bg-fuchsia-300/10 px-2.5 py-1.5 text-[10px] text-fuchsia-200">
        В АРХИВ
      </motion.div>
      <div className="shrink-0 border-b border-white/10 bg-gradient-to-br from-fuchsia-500/15 to-cyan-400/10 p-5 pb-4">
        <IdeaHeader card={card} />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-5 pt-4 select-text"><IdeaBody card={card} /></div>
    </motion.div>
  )
}

/* ───────── полноэкранный просмотр (стопки «Анализ» и «Архив») ───────── */
function Detail({ card, onClose, onAction }: { card: Card; onClose: () => void; onAction: (c: Card, a: CardAction) => void }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  const st = card.state
  const btn = 'flex items-center gap-1.5 border px-3 py-2 text-[13px] transition'
  return (
    <motion.div className="fixed inset-0 z-40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className="absolute inset-0 bg-[#05031a]/70 backdrop-blur-sm" onClick={onClose} />
      <motion.div role="dialog" aria-label={card.niche} className="px-box absolute inset-x-0 bottom-0 top-10 mx-auto flex max-w-[720px] flex-col sm:inset-y-6"
        initial={{ y: 40 }} animate={{ y: 0 }} exit={{ y: 40 }} transition={{ duration: 0.2 }}>
        <div className="flex shrink-0 items-start gap-3 border-b border-white/10 bg-gradient-to-br from-fuchsia-500/15 to-cyan-400/10 p-5 pb-4">
          <div className="min-w-0 flex-1"><IdeaHeader card={card} /></div>
          <button onClick={onClose} aria-label="Закрыть" className="grid h-8 w-8 shrink-0 place-items-center text-white/60 hover:text-white"><X size={18} /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-5">
          {st === 'deep_done' && card.plan && (
            <div className="mb-6 border border-cyan-300/30 bg-cyan-300/[.05] p-4">
              <p className="px-font mb-3 text-[9px] text-cyan-200">ПЛАН ЗАПУСКА · АГЕНТ 4</p>
              <PlanView plan={card.plan} />
            </div>
          )}
          {(st === 'deep' || st === 'deep_running') && (
            <div className="mb-6 flex items-start gap-3 border border-amber-300/30 bg-amber-300/[.05] p-4 text-[14px] text-amber-100">
              <Loader2 size={18} className="mt-0.5 shrink-0 animate-spin" />
              <span>{st === 'deep' ? 'Идея в очереди у агента 4.' : 'Агент 4 ищет источники и пишет план запуска.'} Обычно это 1–3 минуты, страница обновится сама.</span>
            </div>
          )}
          {st === 'deep_failed' && (
            <div className="mb-6 border border-rose-300/30 bg-rose-300/[.05] p-4 text-[14px] text-rose-100">
              Не получилось составить план{card.error ? `: ${card.error}` : ''}. Можно повторить.
            </div>
          )}
          <p className="px-font mb-3 text-[9px] text-white/50">ЧТО МЫ ЗНАЕМ ОБ ИДЕЕ</p>
          <IdeaBody card={card} />
        </div>
        <div className="flex shrink-0 flex-wrap gap-2 border-t border-white/10 p-4">
          {st === 'deep_failed' && <button onClick={() => onAction(card, 'retry')} className={`${btn} border-cyan-300/50 bg-cyan-300/10 text-cyan-50 hover:bg-cyan-300/20`}><RotateCcw size={14} />Повторить</button>}
          {(st === 'deep_done' || st === 'deep_failed') && <button onClick={() => onAction(card, 'archive')} className={`${btn} border-white/20 bg-white/[.06] text-white hover:bg-white/15`}><Archive size={14} />В архив</button>}
          {st === 'archived' && <button onClick={() => onAction(card, 'restore')} className={`${btn} border-white/20 bg-white/[.06] text-white hover:bg-white/15`}><Undo2 size={14} />Вернуть в новые</button>}
          {st === 'archived' && <button onClick={() => onAction(card, 'deep')} className={`${btn} border-cyan-300/50 bg-cyan-300/10 text-cyan-50 hover:bg-cyan-300/20`}><Microscope size={14} />Глубокий анализ</button>}
        </div>
      </motion.div>
    </motion.div>
  )
}

const STATE_CHIP: Record<string, { text: string; tone: 'amber' | 'green' | 'red' | 'cyan' }> = {
  deep: { text: 'в очереди', tone: 'amber' }, deep_running: { text: 'агент 4 работает', tone: 'amber' },
  deep_done: { text: 'план готов', tone: 'green' }, deep_failed: { text: 'сбой', tone: 'red' },
}

function MiniCard({ card, onOpen }: { card: Card; onOpen: () => void }) {
  const chip = STATE_CHIP[card.state]
  return (
    <button onClick={onOpen} className="px-box group flex w-full flex-col gap-2 p-4 text-left transition hover:brightness-125">
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-[16px] font-medium leading-snug text-white">{card.niche}</h3>
        {chip && (
          <Chip tone={chip.tone}>
            {card.state === 'deep_running' && <Loader2 size={12} className="animate-spin" />}{chip.text}
          </Chip>
        )}
      </div>
      <p className="line-clamp-2 text-[13px] leading-snug text-white/70">{card.plan?.headline ?? card.takeaway ?? card.method}</p>
      <div className="vt flex gap-3 text-[16px] leading-tight text-white/50">
        <span>подходит {pc(card.fit)}</span>{card.swiped_at && <span>{ago(Date.parse(card.swiped_at))}</span>}
      </div>
    </button>
  )
}

/* ───────── страница ───────── */
export default function Cards() {
  const [tab, setTab] = useState<Stack>('inbox')
  const [summary, setSummary] = useState<Summary | null>(null)
  const [lists, setLists] = useState<Record<Stack, Card[] | null>>({ inbox: null, deep: null, archive: null })
  const [err, setErr] = useState<string | null>(null)
  const [toast, setToast] = useState<{ text: string; bad?: boolean } | null>(null)
  const [fly, setFly] = useState<Dir | null>(null)
  const [openId, setOpenId] = useState<number | null>(null)

  const refresh = useCallback(async () => {
    try {
      const [s, c] = await Promise.all([getSummary(), getCards(tab)])
      setSummary(s); setLists(l => ({ ...l, [tab]: c })); setErr(null)
    } catch (e) { setErr(e instanceof ApiError ? e.message : 'Ошибка связи') }
  }, [tab])

  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 5000)
    return () => clearInterval(t)
  }, [refresh])

  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), 3500); return () => clearTimeout(t) }, [toast])

  const act = useCallback(async (card: Card, action: CardAction, okText: string) => {
    setLists(l => ({ ...l, inbox: (l.inbox ?? []).filter(c => c.id !== card.id) }))   // сразу убираем из «Новых»
    try { await cardAction(card.id, action); setToast({ text: okText }) }
    catch (e) { setToast({ text: e instanceof ApiError ? e.message : 'Не удалось', bad: true }) }
    setFly(null)
    refresh()
  }, [refresh])

  const swipe = useCallback((card: Card, dir: Dir) => {
    if (dir === 'left') act(card, 'deep', `«${card.niche}» ушла агенту 4: план появится во вкладке «Анализ»`)
    else act(card, 'archive', `«${card.niche}» в архиве`)
  }, [act])

  const detailAction = useCallback(async (card: Card, action: CardAction) => {
    try { await cardAction(card.id, action); setOpenId(null) }
    catch (e) { setToast({ text: e instanceof ApiError ? e.message : 'Не удалось', bad: true }) }
    refresh()
  }, [refresh])

  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (tab !== 'inbox' || openId != null || !lists.inbox?.length) return
      if (e.key === 'ArrowLeft') setFly('left')
      if (e.key === 'ArrowRight') setFly('right')
    }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [tab, openId, lists.inbox])

  const inbox = lists.inbox ?? []
  const list = lists[tab]
  const opened = [...(lists.deep ?? []), ...(lists.archive ?? [])].find(c => c.id === openId) ?? null
  const count = (id: Stack) => (summary ? summary[id] : null)

  return (
    <div className="fixed inset-0 flex flex-col text-white">
      <OceanBackdrop dim={0.55} />

      <header className="relative z-10 flex items-center gap-3 px-3 pb-2 pt-3 sm:px-6 sm:pt-5">
        <RouterLink to="/" aria-label="К океану агентов" className="px-box grid h-10 w-10 shrink-0 place-items-center text-cyan-100 hover:text-white"><ArrowLeft size={18} /></RouterLink>
        <div className="min-w-0">
          <h1 className="px-font text-[11px] leading-none text-white sm:text-[13px]" style={{ textShadow: '0 0 12px rgb(120 200 255 / .8), 2px 2px 0 #1a1060' }}>ХРАНИЛИЩЕ ИДЕЙ</h1>
          <p className="vt mt-1 hidden text-[17px] leading-none text-cyan-200/80 sm:block">влево — глубокий анализ, вправо — в архив</p>
        </div>
        <nav className="ml-auto flex gap-1.5" aria-label="Стопки">
          {TABS.map(t => (
            <button key={t.id} onClick={() => { setTab(t.id); setOpenId(null) }} aria-pressed={tab === t.id}
              className={`px-box flex items-center gap-1.5 px-3 py-2 text-[13px] transition ${tab === t.id ? 'brightness-150 text-white' : 'text-white/60 hover:text-white'}`}>
              <t.icon size={15} /><span className="hidden sm:inline">{t.label}</span>
              {count(t.id) != null && <span className="vt text-[17px] leading-none text-cyan-200">{count(t.id)}</span>}
            </button>
          ))}
        </nav>
      </header>

      <main className="relative z-10 flex min-h-0 flex-1 flex-col px-3 pb-3 sm:px-6 sm:pb-5">
        {err && (
          <div className="px-box mx-auto my-auto max-w-md p-5 text-center">
            <p className="px-font text-[10px] text-rose-200">НЕТ СВЯЗИ</p>
            <p className="mt-3 text-[14px] text-white/85">{err}</p>
            <p className="vt mt-2 text-[17px] leading-tight text-white/55">Запустите сервер карточек: <code>python api.py</code> или <code>docker compose up -d</code>.</p>
          </div>
        )}

        {!err && tab === 'inbox' && (
          <>
            <div className="relative mx-auto my-3 min-h-0 w-full max-w-[540px] flex-1">
              {list === null && <div className="grid h-full place-items-center"><Loader2 className="animate-spin text-cyan-200" /></div>}
              {list !== null && inbox.length === 0 && (
                <div className="px-box mx-auto my-auto flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
                  <Inbox size={34} className="text-cyan-200/70" />
                  <p className="px-font text-[10px] text-white">ПУСТО</p>
                  <p className="max-w-xs text-[14px] text-white/70">Здесь появляются идеи, которые приходят в Telegram. Новых карточек пока нет.</p>
                </div>
              )}
              {inbox.length > 0 && (
                <>
                  {inbox.slice(1, 3).reverse().map((c, i, a) => (
                    <div key={c.id} className="px-box absolute inset-0" style={{ transform: `translateY(${(a.length - i) * 10}px) scale(${1 - (a.length - i) * 0.035})`, opacity: 0.55 }} />
                  ))}
                  <AnimatePresence mode="popLayout">
                    <SwipeCard key={inbox[0].id} card={inbox[0]} fly={fly} onSwipe={swipe} />
                  </AnimatePresence>
                </>
              )}
            </div>
            <div className="mx-auto flex w-full max-w-[540px] shrink-0 items-center justify-center gap-10 pb-1">
              <button onClick={() => setFly('left')} disabled={!inbox.length} aria-label="Глубокий анализ (влево)"
                className="px-box group flex h-16 w-16 flex-col items-center justify-center gap-0.5 text-cyan-200 transition hover:brightness-150 disabled:opacity-30">
                <Microscope size={22} /><span className="vt text-[14px] leading-none">← анализ</span>
              </button>
              <button onClick={() => setFly('right')} disabled={!inbox.length} aria-label="В архив (вправо)"
                className="px-box group flex h-16 w-16 flex-col items-center justify-center gap-0.5 text-fuchsia-200 transition hover:brightness-150 disabled:opacity-30">
                <Archive size={22} /><span className="vt text-[14px] leading-none">архив →</span>
              </button>
            </div>
          </>
        )}

        {!err && tab !== 'inbox' && (
          <div className="mx-auto mt-2 min-h-0 w-full max-w-[1000px] flex-1 overflow-y-auto pb-2">
            {list === null && <div className="grid h-40 place-items-center"><Loader2 className="animate-spin text-cyan-200" /></div>}
            {list !== null && list.length === 0 && (
              <div className="px-box mx-auto mt-10 max-w-sm p-6 text-center">
                <p className="px-font text-[10px] text-white">ПУСТО</p>
                <p className="mt-3 text-[14px] text-white/70">
                  {tab === 'deep' ? 'Смахните карточку влево, и агент 4 составит подробный план запуска. Он появится здесь.' : 'Смахнутые вправо идеи лежат здесь, их можно вернуть.'}
                </p>
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {list?.map(c => <MiniCard key={c.id} card={c} onOpen={() => setOpenId(c.id)} />)}
            </div>
          </div>
        )}
      </main>

      <AnimatePresence>
        {opened && <Detail key={opened.id} card={opened} onClose={() => setOpenId(null)} onAction={detailAction} />}
      </AnimatePresence>

      <AnimatePresence>
        {toast && (
          <motion.div key={toast.text} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} role="status"
            className={`px-box vt fixed bottom-24 left-1/2 z-50 max-w-[90vw] -translate-x-1/2 px-4 py-2 text-[18px] leading-tight sm:bottom-8 ${toast.bad ? 'text-rose-200' : 'text-cyan-100'}`}>
            {toast.text}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
