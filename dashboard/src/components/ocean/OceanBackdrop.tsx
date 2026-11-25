import { useEffect, useRef } from 'react'
import { computeLayout, OceanEngine } from './engine'

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))

/** Живой океан без агентов — фон для других экранов (та же сцена, что на главном). */
export default function OceanBackdrop({ dim = 0.5 }: { dim?: number }) {
  const cvs = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = cvs.current
    if (!canvas) return
    const engine = new OceanEngine(canvas)
    let scale = 4
    const fit = () => {
      const vw = window.innerWidth, vh = window.innerHeight
      scale = clamp(Math.round(Math.min(vw / 300, vh / 190)), 3, 6)
      const w = Math.ceil(vw / scale), h = Math.ceil(vh / scale)
      canvas.style.width = `${w * scale}px`
      canvas.style.height = `${h * scale}px`
      engine.resize(w, h)
      engine.setLayout(computeLayout([], w, h))
    }
    fit()
    engine.start()
    window.addEventListener('resize', fit)
    return () => { window.removeEventListener('resize', fit); engine.stop() }
  }, [])
  return (
    <div className="pointer-events-none fixed inset-0 overflow-hidden bg-[#0a0830]" aria-hidden>
      <canvas ref={cvs} style={{ imageRendering: 'pixelated', position: 'absolute', left: 0, top: 0 }} />
      <div className="absolute inset-0" style={{ background: `rgba(5,3,26,${dim})` }} />
    </div>
  )
}
