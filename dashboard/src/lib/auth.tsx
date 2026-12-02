import { createContext, useCallback, useContext, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Loader2, LockKeyhole } from 'lucide-react'
import OceanBackdrop from '../components/ocean/OceanBackdrop'
import { ApiError, call } from './cardsApi'

interface AuthInfo { required: boolean; logout: () => void }
const Ctx = createContext<AuthInfo>({ required: false, logout: () => {} })
export const useAuth = () => useContext(Ctx)

function Login({ onDone }: { onDone: () => void }) {
  const [pw, setPw] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try {
      await call('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: pw }) })
      setPw('')
      onDone()
    } catch (e2) { setErr(e2 instanceof ApiError ? e2.message : 'Не удалось войти') }
    setBusy(false)
  }
  return (
    <div className="fixed inset-0 grid place-items-center px-4 text-white">
      <OceanBackdrop dim={0.55} />
      <form onSubmit={submit} className="px-box relative z-10 w-full max-w-sm p-6">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center bg-gradient-to-br from-fuchsia-500/40 to-cyan-400/40"><LockKeyhole size={19} /></span>
          <div>
            <h1 className="px-font text-[12px]" style={{ textShadow: '0 0 12px rgb(120 200 255 / .8), 2px 2px 0 #1a1060' }}>NEXUS</h1>
            <p className="vt text-[18px] leading-none text-cyan-200/80">вход по паролю</p>
          </div>
        </div>
        <label className="mt-5 block text-sm text-white/80" htmlFor="pw">Пароль</label>
        <input id="pw" type="password" autoFocus autoComplete="current-password" value={pw} onChange={e => setPw(e.target.value)} maxLength={200}
          className="mt-1.5 w-full border border-white/25 bg-black/30 px-3 py-2.5 text-[15px] text-white outline-none focus:border-cyan-300/70" />
        {err && <p role="alert" className="mt-3 border border-rose-300/40 bg-rose-500/10 p-2.5 text-[14px] text-rose-100">{err}</p>}
        <button type="submit" disabled={busy || !pw}
          className="mt-4 flex w-full items-center justify-center gap-2 border border-cyan-300/50 bg-cyan-300/10 py-2.5 text-[14px] text-cyan-50 transition hover:bg-cyan-300/20 disabled:opacity-40">
          {busy && <Loader2 size={15} className="animate-spin" />}Войти
        </button>
        <p className="vt mt-4 text-[16px] leading-tight text-white/45">Пароль задан в файле .env (ACCESS_PASSWORD).</p>
      </form>
    </div>
  )
}

/** Закрывает сайт паролем, если на сервере задан ACCESS_PASSWORD. Если API недоступен или пароль не нужен, пускает как обычно. */
export function AuthGate({ children }: { children: ReactNode }) {
  const [st, setSt] = useState({ ready: false, required: false, authed: true })
  const refresh = useCallback(async () => {
    try {
      const r = await fetch('/api/auth/status', { cache: 'no-store' })
      const j = await r.json()
      setSt({ ready: true, required: !!j.required, authed: !!j.authed })
    } catch { setSt({ ready: true, required: false, authed: true }) }
  }, [])
  useEffect(() => {
    refresh()
    const h = () => setSt(s => ({ ...s, authed: false }))
    window.addEventListener('nexus-auth-required', h)
    return () => window.removeEventListener('nexus-auth-required', h)
  }, [refresh])
  const logout = useCallback(async () => {
    try { await call('/api/auth/logout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }) } catch { /* всё равно выходим */ }
    setSt(s => ({ ...s, authed: false }))
  }, [])

  if (!st.ready) return <div className="fixed inset-0 bg-[#0a0830]" />
  if (st.required && !st.authed) return <Login onDone={refresh} />
  return <Ctx.Provider value={{ required: st.required, logout }}>{children}</Ctx.Provider>
}
