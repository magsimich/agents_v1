import { useCallback, useEffect, useRef, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowLeft, Copy, FileText, Globe, Loader2, Play, Plus, ShieldCheck, Sparkles, Trash2, Upload, X } from 'lucide-react'
import OceanBackdrop from '../components/ocean/OceanBackdrop'
import MarkdownLite from '../components/cards/MarkdownLite'
import { Chip } from '../components/cards/IdeaBody'
import { ago } from '../lib/utils'
import { ApiError } from '../lib/cardsApi'
import {
  deleteDocument, getDocument, getSkill, listDocuments, listSkills, skillAction, SKILL_TEMPLATE, uploadSkill,
  type DocFull, type DocInfo, type SkillInfo, type SkillRun,
} from '../lib/skillsApi'

const TRIGGER: Record<string, (s: SkillInfo) => string> = {
  manual: () => 'вручную',
  interval: s => `каждые ${s.every_minutes >= 60 && s.every_minutes % 60 === 0 ? `${s.every_minutes / 60} ч` : `${s.every_minutes} мин`}`,
  after_report: () => 'после каждого отчёта',
}
const ACTION_LABEL: Record<string, string> = { fetch_url: 'открыл страницу', get_json: 'запросил API', save_document: 'сохранил документ', finish: 'завершил', invalid: 'ответ не по формату' }
const errText = (e: unknown) => (e instanceof ApiError ? e.message : 'Не удалось')

function Switch({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button role="switch" aria-checked={on} aria-label={label} onClick={() => onChange(!on)}
      className={`relative h-6 w-11 shrink-0 border transition ${on ? 'border-cyan-300 bg-cyan-400/40' : 'border-white/25 bg-white/10'}`}>
      <i className={`absolute top-0.5 h-4 w-4 transition-all ${on ? 'left-6 bg-white' : 'left-0.5 bg-white/60'}`} />
    </button>
  )
}

function RunStatusChip({ run, open }: { run: SkillRun | null; open: number }) {
  if (open && run?.status === 'running') return <Chip tone="amber"><Loader2 size={12} className="animate-spin" />работает</Chip>
  if (open) return <Chip tone="amber">в очереди</Chip>
  if (!run) return <Chip>ещё не запускался</Chip>
  if (run.status === 'failed') return <Chip tone="red">сбой</Chip>
  return <Chip tone="green">готово{run.finished_at ? ` · ${ago(Date.parse(run.finished_at))}` : ''}</Chip>
}

/* ───────── карточка скилла ───────── */
function SkillCard({ s, onOpen, onToggle, onRun }: { s: SkillInfo; onOpen: () => void; onToggle: (v: boolean) => void; onRun: () => void }) {
  return (
    <div className="px-box flex flex-col gap-3 p-4">
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center bg-gradient-to-br from-fuchsia-500/40 to-cyan-400/40 text-white"><Sparkles size={17} /></span>
        <div className="min-w-0 flex-1">
          <h3 className="text-[16px] font-medium leading-snug text-white">{s.title}</h3>
          <p className="mt-0.5 line-clamp-2 text-[13px] leading-snug text-white/65">{s.description || 'Без описания'}</p>
        </div>
        <Switch on={s.enabled} onChange={onToggle} label={`${s.enabled ? 'Выключить' : 'Включить'} скилл ${s.title}`} />
      </div>
      <div className="flex flex-wrap gap-1.5">
        <Chip>{TRIGGER[s.trigger]?.(s) ?? s.trigger}</Chip>
        {s.hosts.slice(0, 2).map(h => <Chip key={h} tone="pink"><Globe size={12} />{h}</Chip>)}
        <Chip tone="amber"><FileText size={12} />документов {s.stats.docs}</Chip>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <RunStatusChip run={s.last_run} open={s.stats.open} />
        {!s.enabled && <span className="vt text-[16px] text-white/45">выключен: по расписанию не запускается</span>}
      </div>
      {s.last_run?.status === 'failed' && s.last_run.error && <p className="vt text-[16px] leading-tight text-rose-200/90">{s.last_run.error}</p>}
      {s.last_run?.status === 'done' && s.last_run.summary && <p className="vt text-[16px] leading-tight text-white/60">{s.last_run.summary}</p>}
      <div className="mt-auto flex gap-2">
        <button onClick={onRun} disabled={s.stats.open > 0}
          className="flex flex-1 items-center justify-center gap-1.5 border border-cyan-300/50 bg-cyan-300/10 py-2 text-[13px] text-cyan-50 transition hover:bg-cyan-300/20 disabled:opacity-40">
          <Play size={13} />Запустить
        </button>
        <button onClick={onOpen} className="flex-1 border border-white/20 bg-white/[.06] py-2 text-[13px] text-white transition hover:bg-white/15">Подробнее</button>
      </div>
    </div>
  )
}

/* ───────── подробности скилла ───────── */
function SkillDetail({ name, onClose, onChanged, toast }: { name: string; onClose: () => void; onChanged: () => void; toast: (t: string, bad?: boolean) => void }) {
  const [s, setS] = useState<SkillInfo | null>(null)
  const [task, setTask] = useState('')
  const [sure, setSure] = useState(false)
  const load = useCallback(() => getSkill(name).then(setS).catch(e => toast(errText(e), true)), [name, toast])
  useEffect(() => { load(); const t = setInterval(load, 4000); return () => clearInterval(t) }, [load])
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])

  const run = async () => {
    try { await skillAction(name, 'run', task.trim()); toast('Запуск поставлен в очередь: агент возьмёт его через несколько секунд'); setTask(''); load(); onChanged() }
    catch (e) { toast(errText(e), true) }
  }
  const del = async () => {
    try { await skillAction(name, 'delete'); toast('Скилл удалён'); onChanged(); onClose() } catch (e) { toast(errText(e), true) }
  }
  return (
    <motion.div className="fixed inset-0 z-40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className="absolute inset-0 bg-[#05031a]/70 backdrop-blur-sm" onClick={onClose} />
      <motion.div role="dialog" aria-label="Скилл" className="px-box absolute inset-x-0 bottom-0 top-10 mx-auto flex max-w-[760px] flex-col sm:inset-y-6"
        initial={{ y: 40 }} animate={{ y: 0 }} exit={{ y: 40 }} transition={{ duration: 0.2 }}>
        <div className="flex shrink-0 items-start gap-3 border-b border-white/10 bg-gradient-to-br from-fuchsia-500/15 to-cyan-400/10 p-5 pb-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-[20px] font-semibold leading-tight text-white">{s?.title ?? name}</h2>
            <p className="vt mt-1 text-[17px] leading-tight text-white/65">{s?.description}</p>
          </div>
          <button onClick={onClose} aria-label="Закрыть" className="grid h-8 w-8 shrink-0 place-items-center text-white/60 hover:text-white"><X size={18} /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-5 text-[14px] text-white/90">
          {!s && <div className="grid h-32 place-items-center"><Loader2 className="animate-spin text-cyan-200" /></div>}
          {s && (
            <>
              <section className="border border-emerald-300/30 bg-emerald-300/[.05] p-3.5">
                <p className="flex items-center gap-2 font-medium text-emerald-100"><ShieldCheck size={16} />Что этот скилл может</p>
                <ul className="mt-2 space-y-1 text-white/85">
                  <li>Читать сайты: {s.hosts.length ? s.hosts.join(', ') : 'нет, сеть закрыта'}</li>
                  <li>Действия: {s.tools.map(t => ACTION_LABEL[t] ?? t).join(', ')}</li>
                  <li>Запуск: {TRIGGER[s.trigger]?.(s)}{s.after ? `, нить на сцене от агента «${s.after}»` : ''}. Не больше {s.max_steps} шагов за раз</li>
                </ul>
                <p className="vt mt-2 text-[16px] leading-tight text-white/55">Отправлять данные наружу, нажимать кнопки на сайтах и запускать код скилл не может.</p>
              </section>

              <div className="mt-5">
                <p className="px-font mb-1.5 text-[8px] text-cyan-300/90">ЗАПУСТИТЬ СЕЙЧАС</p>
                <textarea value={task} onChange={e => setTask(e.target.value)} rows={2} maxLength={1500} placeholder="Задача для этого запуска (необязательно)"
                  className="w-full resize-none border border-white/20 bg-black/30 p-2.5 text-[14px] text-white outline-none placeholder:text-white/35 focus:border-cyan-300/60" />
                <button onClick={run} disabled={s.stats.open > 0}
                  className="mt-2 flex items-center gap-1.5 border border-cyan-300/50 bg-cyan-300/10 px-3.5 py-2 text-[13px] text-cyan-50 transition hover:bg-cyan-300/20 disabled:opacity-40">
                  <Play size={13} />{s.stats.open ? 'Уже в очереди или идёт' : 'Запустить'}
                </button>
              </div>

              <p className="px-font mb-1.5 mt-6 text-[8px] text-cyan-300/90">ПОСЛЕДНИЕ ЗАПУСКИ</p>
              {!s.runs?.length && <p className="text-white/50">Запусков пока не было.</p>}
              <div className="space-y-2.5">
                {s.runs?.map(r => (
                  <div key={r.id} className="border border-white/10 bg-white/[.03] p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <RunStatusChip run={r} open={r.status === 'queued' || r.status === 'running' ? 1 : 0} />
                      <span className="vt text-[16px] text-white/50">{r.created_at ? ago(Date.parse(r.created_at)) : ''} · {r.trigger === 'manual' ? 'вручную' : r.trigger === 'interval' ? 'по расписанию' : 'после отчёта'}</span>
                    </div>
                    {r.summary && <p className="mt-1.5 text-white/80">{r.summary}</p>}
                    {r.error && <p className="mt-1.5 text-rose-200">{r.error}</p>}
                    {!!r.log?.length && (
                      <ol className="vt mt-2 space-y-0.5 text-[16px] leading-tight text-white/55">
                        {r.log.map(st => (
                          <li key={st.n} className={st.ok ? '' : 'text-rose-200/80'}>
                            {st.n}. {ACTION_LABEL[st.action] ?? st.action}{st.url ? ` · ${st.url.replace(/^https?:\/\//, '').slice(0, 70)}` : ''}{st.error ? ` · ${st.error}` : ''}
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                ))}
              </div>

              <p className="px-font mb-1.5 mt-6 text-[8px] text-cyan-300/90">ИНСТРУКЦИЯ АГЕНТУ</p>
              <pre className="max-h-72 overflow-auto whitespace-pre-wrap border border-white/10 bg-black/30 p-3 text-[13px] leading-relaxed text-white/80">{s.body}</pre>
            </>
          )}
        </div>
        <div className="flex shrink-0 gap-2 border-t border-white/10 p-4">
          {!sure
            ? <button onClick={() => setSure(true)} className="flex items-center gap-1.5 border border-white/20 bg-white/[.06] px-3 py-2 text-[13px] text-white/80 transition hover:bg-rose-500/20 hover:text-rose-100"><Trash2 size={14} />Удалить скилл</button>
            : <>
                <button onClick={del} className="flex items-center gap-1.5 border border-rose-300/60 bg-rose-500/25 px-3 py-2 text-[13px] text-rose-50"><Trash2 size={14} />Да, удалить (документы останутся)</button>
                <button onClick={() => setSure(false)} className="border border-white/20 px-3 py-2 text-[13px] text-white/70">Отмена</button>
              </>}
        </div>
      </motion.div>
    </motion.div>
  )
}

/* ───────── загрузка скилла ───────── */
function UploadModal({ onClose, onDone, toast }: { onClose: () => void; onDone: (name: string) => void; toast: (t: string, bad?: boolean) => void }) {
  const [text, setText] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const send = async () => {
    setBusy(true); setErr(null)
    try { const s = await uploadSkill(text); toast(`Скилл «${s.title}» загружен. Он выключен: включите его переключателем`); onDone(s.name) }
    catch (e) { setErr(errText(e)) }
    setBusy(false)
  }
  return (
    <motion.div className="fixed inset-0 z-40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className="absolute inset-0 bg-[#05031a]/70 backdrop-blur-sm" onClick={onClose} />
      <motion.div role="dialog" aria-label="Загрузить скилл" className="px-box absolute inset-x-0 bottom-0 top-10 mx-auto flex max-w-[760px] flex-col sm:inset-y-6"
        initial={{ y: 40 }} animate={{ y: 0 }} exit={{ y: 40 }} transition={{ duration: 0.2 }}>
        <div className="flex shrink-0 items-start gap-3 p-5 pb-3">
          <div className="min-w-0 flex-1">
            <h2 className="px-font text-[11px] text-white">ЗАГРУЗИТЬ СКИЛЛ</h2>
            <p className="vt mt-1.5 text-[17px] leading-tight text-cyan-100/70">Файл SKILL.md: шапка с правами и инструкция для агента. Чужие скиллы сначала прочитайте.</p>
          </div>
          <button onClick={onClose} aria-label="Закрыть" className="grid h-8 w-8 shrink-0 place-items-center text-white/60 hover:text-white"><X size={18} /></button>
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-3 px-5 pb-3">
          <div className="flex flex-wrap gap-2">
            <button onClick={() => file.current?.click()} className="flex items-center gap-1.5 border border-white/20 bg-white/[.06] px-3 py-1.5 text-[13px] text-white hover:bg-white/15"><Upload size={14} />Выбрать файл</button>
            <button onClick={() => setText(SKILL_TEMPLATE)} className="flex items-center gap-1.5 border border-white/20 bg-white/[.06] px-3 py-1.5 text-[13px] text-white hover:bg-white/15"><FileText size={14} />Вставить шаблон</button>
            <input ref={file} type="file" accept=".md,.txt,text/markdown,text/plain" className="hidden"
              onChange={async e => { const f = e.target.files?.[0]; if (f) setText(await f.text()); e.target.value = '' }} />
          </div>
          <textarea value={text} onChange={e => setText(e.target.value)} spellCheck={false} placeholder="Вставьте текст SKILL.md сюда"
            className="min-h-0 flex-1 resize-none border border-white/20 bg-black/30 p-3 font-mono text-[13px] leading-relaxed text-white outline-none placeholder:text-white/35 focus:border-cyan-300/60" />
          {err && <p role="alert" className="border border-rose-300/40 bg-rose-500/10 p-2.5 text-[14px] text-rose-100">{err}</p>}
        </div>
        <div className="flex shrink-0 gap-2 border-t border-white/10 p-4">
          <button onClick={send} disabled={busy || !text.trim()} className="flex items-center gap-1.5 border border-cyan-300/50 bg-cyan-300/10 px-4 py-2 text-[13px] text-cyan-50 transition hover:bg-cyan-300/20 disabled:opacity-40">
            {busy ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}Загрузить
          </button>
          <button onClick={onClose} className="border border-white/20 px-4 py-2 text-[13px] text-white/70">Отмена</button>
        </div>
      </motion.div>
    </motion.div>
  )
}

/* ───────── документ ───────── */
function DocModal({ id, onClose, onDeleted, toast }: { id: number; onClose: () => void; onDeleted: () => void; toast: (t: string, bad?: boolean) => void }) {
  const [d, setD] = useState<DocFull | null>(null)
  useEffect(() => { getDocument(id).then(setD).catch(e => toast(errText(e), true)) }, [id, toast])
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  return (
    <motion.div className="fixed inset-0 z-40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <div className="absolute inset-0 bg-[#05031a]/70 backdrop-blur-sm" onClick={onClose} />
      <motion.div role="dialog" aria-label="Документ" className="px-box absolute inset-x-0 bottom-0 top-10 mx-auto flex max-w-[820px] flex-col sm:inset-y-6"
        initial={{ y: 40 }} animate={{ y: 0 }} exit={{ y: 40 }} transition={{ duration: 0.2 }}>
        <div className="flex shrink-0 items-start gap-3 border-b border-white/10 bg-gradient-to-br from-fuchsia-500/15 to-cyan-400/10 p-5 pb-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-[20px] font-semibold leading-tight text-white">{d?.title ?? '…'}</h2>
            {d && <p className="vt mt-1 text-[17px] text-white/60">{d.skill} · {ago(Date.parse(d.created_at))} · файл {d.path}</p>}
          </div>
          <button onClick={onClose} aria-label="Закрыть" className="grid h-8 w-8 shrink-0 place-items-center text-white/60 hover:text-white"><X size={18} /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-5 select-text">{d ? <MarkdownLite text={d.markdown} /> : <Loader2 className="animate-spin text-cyan-200" />}</div>
        <div className="flex shrink-0 gap-2 border-t border-white/10 p-4">
          <button disabled={!d} onClick={() => { if (d) navigator.clipboard?.writeText(d.markdown).then(() => toast('Текст скопирован')) }}
            className="flex items-center gap-1.5 border border-white/20 bg-white/[.06] px-3 py-2 text-[13px] text-white transition hover:bg-white/15 disabled:opacity-40"><Copy size={14} />Копировать</button>
          <button disabled={!d} onClick={async () => { try { await deleteDocument(id); toast('Документ удалён'); onDeleted(); onClose() } catch (e) { toast(errText(e), true) } }}
            className="flex items-center gap-1.5 border border-white/20 bg-white/[.06] px-3 py-2 text-[13px] text-white/80 transition hover:bg-rose-500/20 hover:text-rose-100 disabled:opacity-40"><Trash2 size={14} />Удалить</button>
        </div>
      </motion.div>
    </motion.div>
  )
}

/* ───────── страница ───────── */
export default function Skills() {
  const [tab, setTab] = useState<'skills' | 'docs'>('skills')
  const [skills, setSkills] = useState<SkillInfo[] | null>(null)
  const [docs, setDocs] = useState<DocInfo[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [toast, setToastState] = useState<{ text: string; bad?: boolean } | null>(null)
  const [upload, setUpload] = useState(false)
  const [openSkill, setOpenSkill] = useState<string | null>(null)
  const [openDoc, setOpenDoc] = useState<number | null>(null)
  const setToast = useCallback((text: string, bad?: boolean) => setToastState({ text, bad }), [])

  const refresh = useCallback(async () => {
    try {
      const [s, d] = await Promise.all([listSkills(), listDocuments()])
      setSkills(s); setDocs(d); setErr(null)
    } catch (e) { setErr(errText(e)) }
  }, [])
  useEffect(() => { refresh(); const t = setInterval(refresh, 5000); return () => clearInterval(t) }, [refresh])
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToastState(null), 4000); return () => clearTimeout(t) }, [toast])

  const toggle = async (s: SkillInfo, on: boolean) => {
    setSkills(l => l?.map(x => (x.name === s.name ? { ...x, enabled: on } : x)) ?? l)
    try { await skillAction(s.name, on ? 'enable' : 'disable'); setToast(on ? `«${s.title}» включён` : `«${s.title}» выключен`) }
    catch (e) { setToast(errText(e), true) }
    refresh()
  }
  const run = async (s: SkillInfo) => {
    try { await skillAction(s.name, 'run'); setToast(`«${s.title}»: запуск в очереди, агент возьмёт его через несколько секунд`) }
    catch (e) { setToast(errText(e), true) }
    refresh()
  }

  return (
    <div className="fixed inset-0 flex flex-col text-white">
      <OceanBackdrop dim={0.6} />
      <header className="relative z-10 flex items-center gap-3 px-3 pb-2 pt-3 sm:px-6 sm:pt-5">
        <RouterLink to="/" aria-label="К океану агентов" className="px-box grid h-10 w-10 shrink-0 place-items-center text-cyan-100 hover:text-white"><ArrowLeft size={18} /></RouterLink>
        <div className="min-w-0">
          <h1 className="px-font text-[11px] leading-none text-white sm:text-[13px]" style={{ textShadow: '0 0 12px rgb(120 200 255 / .8), 2px 2px 0 #1a1060' }}>СКИЛЛЫ</h1>
          <p className="vt mt-1 hidden text-[17px] leading-none text-cyan-200/80 sm:block">умения агентов: читают сайты и создают документы</p>
        </div>
        <nav className="ml-auto flex gap-1.5" aria-label="Разделы">
          {([['skills', 'Скиллы', Sparkles, skills?.length], ['docs', 'Результаты', FileText, docs?.length]] as const).map(([id, label, Ico, n]) => (
            <button key={id} onClick={() => setTab(id)} aria-pressed={tab === id}
              className={`px-box flex items-center gap-1.5 px-3 py-2 text-[13px] transition ${tab === id ? 'text-white brightness-150' : 'text-white/60 hover:text-white'}`}>
              <Ico size={15} /><span className="hidden sm:inline">{label}</span>{n != null && <span className="vt text-[17px] leading-none text-cyan-200">{n}</span>}
            </button>
          ))}
          <button onClick={() => setUpload(true)} className="px-box flex items-center gap-1.5 bg-fuchsia-600/40 px-3 py-2 text-[13px] text-white transition hover:brightness-125"><Plus size={15} /><span className="hidden sm:inline">Загрузить</span></button>
        </nav>
      </header>

      <main className="relative z-10 min-h-0 flex-1 overflow-y-auto px-3 pb-4 sm:px-6">
        <div className="mx-auto w-full max-w-[1100px]">
          {err && (
            <div className="px-box mx-auto mt-10 max-w-md p-5 text-center">
              <p className="px-font text-[10px] text-rose-200">НЕТ СВЯЗИ</p>
              <p className="mt-3 text-[14px] text-white/85">{err}</p>
              <p className="vt mt-2 text-[17px] leading-tight text-white/55">Запустите сервер: <code>python api.py</code> или <code>docker compose up -d</code>.</p>
            </div>
          )}

          {!err && tab === 'skills' && (
            <>
              <div className="px-box mt-2 flex items-start gap-3 p-3.5 text-[14px] text-white/80">
                <ShieldCheck size={18} className="mt-0.5 shrink-0 text-emerald-200" />
                <p>Скилл читает только те сайты, которые вы разрешили в его шапке, и сохраняет документы. Отправлять данные наружу, нажимать кнопки и запускать код он не может.
                  Новые скиллы загружаются выключенными: включите, когда прочитаете.</p>
              </div>
              {skills === null && <div className="grid h-40 place-items-center"><Loader2 className="animate-spin text-cyan-200" /></div>}
              {skills?.length === 0 && (
                <div className="px-box mx-auto mt-8 max-w-sm p-6 text-center">
                  <p className="px-font text-[10px] text-white">ПУСТО</p>
                  <p className="mt-3 text-[14px] text-white/70">Скиллов нет. Загрузите свой файл SKILL.md или начните с шаблона.</p>
                </div>
              )}
              <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {skills?.map(s => <SkillCard key={s.name} s={s} onOpen={() => setOpenSkill(s.name)} onToggle={v => toggle(s, v)} onRun={() => run(s)} />)}
              </div>
            </>
          )}

          {!err && tab === 'docs' && (
            <>
              {docs === null && <div className="grid h-40 place-items-center"><Loader2 className="animate-spin text-cyan-200" /></div>}
              {docs?.length === 0 && (
                <div className="px-box mx-auto mt-10 max-w-sm p-6 text-center">
                  <p className="px-font text-[10px] text-white">ПУСТО</p>
                  <p className="mt-3 text-[14px] text-white/70">Документы, которые создают скиллы, появятся здесь и в папке documents.</p>
                </div>
              )}
              <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {docs?.map(d => (
                  <button key={d.id} onClick={() => setOpenDoc(d.id)} className="px-box flex flex-col gap-2 p-4 text-left transition hover:brightness-125">
                    <h3 className="text-[16px] font-medium leading-snug text-white">{d.title}</h3>
                    <p className="line-clamp-3 text-[13px] leading-snug text-white/65">{d.preview.replace(/[#*|`-]+/g, ' ').replace(/\s+/g, ' ').trim()}</p>
                    <p className="vt text-[16px] text-white/45">{d.skill} · {ago(Date.parse(d.created_at))}</p>
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      </main>

      <AnimatePresence>
        {upload && <UploadModal onClose={() => setUpload(false)} onDone={name => { setUpload(false); refresh(); setOpenSkill(name) }} toast={setToast} />}
        {openSkill && <SkillDetail key={openSkill} name={openSkill} onClose={() => { setOpenSkill(null); refresh() }} onChanged={refresh} toast={setToast} />}
        {openDoc != null && <DocModal key={openDoc} id={openDoc} onClose={() => setOpenDoc(null)} onDeleted={refresh} toast={setToast} />}
      </AnimatePresence>
      <AnimatePresence>
        {toast && (
          <motion.div key={toast.text} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} role="status"
            className={`px-box vt fixed bottom-6 left-1/2 z-50 max-w-[90vw] -translate-x-1/2 px-4 py-2 text-[18px] leading-tight ${toast.bad ? 'text-rose-200' : 'text-cyan-100'}`}>
            {toast.text}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
