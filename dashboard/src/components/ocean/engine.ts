/** Движок «инопланетного океана»: канвас в низком разрешении, который растягивается без сглаживания. */
import {
  css, drawFish, drawGlyph, getSprite, GLYPH_BANG, GLYPH_Z, hexToRgb, mix, mul, SPR_H, SPR_W,
  type RGB, type SpriteKind,
} from './sprites'
import { KNOWN_LINKS, PIPE_KEYS } from '../../lib/pipeline'

export type Mood = 'work' | 'idle' | 'sleep' | 'error'
export interface SceneAgent { id: string; color: string; mood: Mood; done: number; backlog: number; progress: number }
export interface SceneLink { from: string; to: string }
export interface Layout {
  w: number; h: number; portrait: boolean
  pos: Record<string, { x: number; y: number }>
  links: SceneLink[]
}

/* ───────────────────────── раскладка агентов ───────────────────────── */
const PIPE = PIPE_KEYS
const KNOWN = KNOWN_LINKS

export function computeLayout(list: { id: string; real?: string; skill?: boolean; after?: string }[], w: number, h: number, custom?: SceneLink[] | null): Layout {
  const portrait = w < h * 0.85
  const pipe = PIPE.map(k => list.find(a => a.real === k)).filter(Boolean) as { id: string; real?: string }[]
  const chain = pipe.length >= 2 ? pipe : list
  const extras = list.filter(a => !chain.includes(a))
  const pos: Layout['pos'] = {}

  if (!portrait) {
    const m = Math.max(34, w * 0.1)
    chain.forEach((a, i) => {
      const f = chain.length === 1 ? 0.5 : i / (chain.length - 1)
      pos[a.id] = { x: Math.round(m + (w - 2 * m) * f), y: Math.round(h * (0.62 + 0.07 * Math.sin(i * 1.7 + 0.4))) }
    })
    const per = Math.max(3, Math.floor((w - 2 * m) / 62))
    extras.forEach((a, j) => {
      const row = Math.floor(j / per), inRow = Math.min(per, extras.length - row * per), k = j - row * per
      pos[a.id] = { x: Math.round(m + (w - 2 * m) * (k + 0.5) / inRow), y: Math.round(h * (0.31 + row * 0.13 + 0.03 * Math.sin(j * 2.1))) }
    })
  } else {
    const all = [...chain, ...extras]
    const top = h * 0.21, bot = h * 0.8
    all.forEach((a, i) => {
      const f = all.length === 1 ? 0.5 : i / (all.length - 1)
      pos[a.id] = { x: Math.round(w * (i % 2 === 0 ? 0.3 : 0.7)), y: Math.round(top + (bot - top) * f) }
    })
  }

  if (custom) {   // схема, которую пользователь собрал вручную: берём как есть, выбросив связи с несуществующими агентами
    const ids = new Set(list.map(a => a.id)), seen = new Set<string>(), links: SceneLink[] = []
    for (const k of custom) {
      const key = `${k.from}>${k.to}`
      if (k.from !== k.to && ids.has(k.from) && ids.has(k.to) && !seen.has(key)) { seen.add(key); links.push({ from: k.from, to: k.to }) }
    }
    return { w, h, portrait, pos, links }
  }

  const links: SceneLink[] = []
  for (let i = 0; i + 1 < chain.length; i++) links.push({ from: chain[i].id, to: chain[i + 1].id })
  for (const a of extras) {
    if (a.skill) {                       // скилл пользователя: нить идёт от агента, после которого он запускается (если указан)
      const src = a.after ? pipe.find(p => p.real === a.after) : undefined
      if (src) links.push({ from: src.id, to: a.id })
      continue
    }
    const k = KNOWN[a.id]
    if (k && pos[k[0]] && pos[k[1]]) { links.push({ from: k[0], to: k[1] }); continue }
    let best = chain[0], bd = Infinity
    for (const c of chain) {
      const d = Math.hypot(pos[c.id].x - pos[a.id].x, pos[c.id].y - pos[a.id].y)
      if (d < bd) { bd = d; best = c }
    }
    if (best) links.push({ from: a.id, to: best.id })
  }
  return { w, h, portrait, pos, links }
}

/** Узел-«порт» над головой агента: отсюда выходят и сюда приходят нити. */
export const PORT_DY = 18

/** Точки дуги между портами двух агентов. Общая для сцены и для редактора связей (одна и та же кривая). */
export function linkPoints(A: { x: number; y: number }, B: { x: number; y: number }, w: number): [number, number][] {
  const ax = A.x, ay = A.y - PORT_DY, bx = B.x, by = B.y - PORT_DY
  const dx = bx - ax, dy = by - ay, len = Math.hypot(dx, dy) || 1
  const mx = (ax + bx) / 2, my = (ay + by) / 2
  let nx = -dy / len, ny = dx / len
  if (ny > 0) { nx = -nx; ny = -ny }
  if (Math.abs(ny) < 0.35 && nx * (mx - w / 2) < 0) { nx = -nx; ny = -ny }
  const bulge = Math.max(8, len * 0.26)
  const cx = mx + nx * bulge, cy = my + ny * bulge
  const n = Math.max(18, Math.ceil(len / 1.4))
  const pts: [number, number][] = []
  for (let i = 0; i <= n; i++) {
    const t = i / n, u = 1 - t
    pts.push([u * u * ax + 2 * u * t * cx + t * t * bx, u * u * ay + 2 * u * t * cy + t * t * by])
  }
  return pts
}

/* ───────────────────────── утилиты ───────────────────────── */
function mulberry32(a: number) {
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]
const bay = (x: number, y: number) => (BAYER[(y & 3) * 4 + (x & 3)] + 0.5) / 16
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))
const mk = (w: number, h: number) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c }

const WATER: [number, RGB][] = [
  [0, [13, 92, 148]], [0.3, [27, 58, 166]], [0.6, [75, 44, 171]], [0.82, [142, 58, 159]], [1, [42, 18, 89]],
]
function waterAt(t: number): RGB {
  for (let i = 1; i < WATER.length; i++) {
    if (t <= WATER[i][0]) {
      const [t0, c0] = WATER[i - 1], [t1, c1] = WATER[i]
      return mix(c0, c1, (t - t0) / (t1 - t0))
    }
  }
  return WATER[WATER.length - 1][1]
}

interface AgentRT {
  id: string; hex: string; rgb: RGB; mood: Mood; done: number; backlog: number; progress: number
  pulse: number; seed: number; bubbleAcc: number
}
interface LinkRT { a: string; b: string; pts: [number, number][]; acc: number; burst: number; bAcc: number }
interface Packet { l: number; t: number; v: number; big: boolean }
interface Spark { x: number; y: number; vx: number; vy: number; life: number; max: number; c: RGB }
interface Bubble { x: number; y: number; vy: number; ph: number }
interface Jelly { x: number; y: number; vx: number; size: number; ph: number; c: RGB; a: number; len: number }
interface Fish { x: number; y: number; v: number; ph: number; c: string; amp: number }
interface Kelp { x: number; h: number; ph: number; c: RGB; tip: RGB; front: boolean }
interface Light { x: number; y: number; c: RGB; ph: number; r: number }

export class OceanEngine {
  private g: CanvasRenderingContext2D
  w = 0; h = 0
  t = 0
  reduced = false
  selected: string | null = null
  hover: string | null = null
  stats = { inFlight: 0, total: 0 }

  private raf = 0
  private last = 0
  private bg: HTMLCanvasElement | null = null
  private vig: HTMLCanvasElement | null = null
  private floor: Int16Array = new Int16Array(0)
  private layout: Layout | null = null
  private agents = new Map<string, AgentRT>()
  private links: LinkRT[] = []
  private packets: Packet[] = []
  private sparks: Spark[] = []
  private bubbles: Bubble[] = []
  private jellies: Jelly[] = []
  private fish: Fish[] = []
  private kelp: Kelp[] = []
  private lights: Light[] = []
  private plankton: { x: number; y: number; v: number; ph: number }[] = []
  private vents: number[] = []
  private ventAcc = 0

  constructor(private canvas: HTMLCanvasElement) {
    this.g = canvas.getContext('2d', { alpha: false })!
  }

  /* ───────── жизненный цикл ───────── */
  start() {
    cancelAnimationFrame(this.raf)
    this.last = performance.now()
    const loop = (now: number) => {
      this.raf = requestAnimationFrame(loop)
      const el = now - this.last
      if (el < 1000 / 30 - 1) return                    // 30 кадров/с: для пиксель-арта достаточно
      this.last = now
      const dt = this.reduced ? 0 : Math.min(0.1, el / 1000)
      this.update(dt)
      this.draw()
    }
    this.raf = requestAnimationFrame(loop)
  }
  stop() { cancelAnimationFrame(this.raf) }

  resize(w: number, h: number) {
    if (w === this.w && h === this.h) return
    this.w = w; this.h = h
    this.canvas.width = w; this.canvas.height = h
    this.g = this.canvas.getContext('2d', { alpha: false })!
    this.g.imageSmoothingEnabled = false
    this.buildBackground()
    this.populate()
    if (this.layout) this.rebuildLinks()
  }

  setLayout(l: Layout) {
    const prev = this.layout
    this.layout = l
    const same = !!prev && prev.links.length === l.links.length && this.links.length === l.links.length &&
      l.links.every((k, i) => k.from === this.links[i]?.a && k.to === this.links[i]?.b)
    if (same) {
      // агента передвинули: нити изгибаются по-новому, а летящие пакеты остаются
      for (const lk of this.links) lk.pts = linkPoints(l.pos[lk.a], l.pos[lk.b], l.w)
    } else {
      this.rebuildLinks()
    }
  }

  /** Новое состояние агентов из стора. Рост счётчика выполненных задач запускает «пачку» данных. */
  sync(list: SceneAgent[]) {
    const seen = new Set<string>()
    for (const s of list) {
      seen.add(s.id)
      let rt = this.agents.get(s.id)
      if (!rt) {
        rt = { id: s.id, hex: s.color, rgb: hexToRgb(s.color), mood: s.mood, done: s.done, backlog: s.backlog, progress: s.progress, pulse: 0, seed: Math.random() * 100, bubbleAcc: 0 }
        this.agents.set(s.id, rt)
      } else if (s.done > rt.done) {
        for (const l of this.links) if (l.a === s.id) l.burst += 3
      }
      rt.hex = s.color; rt.rgb = hexToRgb(s.color); rt.mood = s.mood; rt.done = s.done; rt.backlog = s.backlog; rt.progress = s.progress
    }
    for (const id of [...this.agents.keys()]) if (!seen.has(id)) this.agents.delete(id)
  }

  /* ───────── построение статики ───────── */
  private buildBackground() {
    const { w, h } = this
    if (w < 8 || h < 8) return
    const rnd = mulberry32(7)
    const c = mk(w, h), g = c.getContext('2d')!
    const img = g.createImageData(w, h)
    const K = 20
    const pal = Array.from({ length: K }, (_, i) => waterAt(i / (K - 1)))
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = clamp(Math.floor((y / (h - 1)) * (K - 1) + bay(x, y)), 0, K - 1)
        const o = (y * w + x) * 4
        img.data[o] = pal[i][0]; img.data[o + 1] = pal[i][1]; img.data[o + 2] = pal[i][2]; img.data[o + 3] = 255
      }
    }
    const blob = (cx: number, cy: number, rx: number, ry: number, col: RGB, k: number) => {
      for (let y = Math.max(0, Math.floor(cy - ry)); y < Math.min(h, cy + ry); y++) {
        for (let x = Math.max(0, Math.floor(cx - rx)); x < Math.min(w, cx + rx); x++) {
          const d = Math.hypot((x - cx) / rx, (y - cy) / ry)
          if (d >= 1) continue
          const v = Math.pow(1 - d, 1.4) * k
          const lvl = Math.floor(v * 5 + bay(x, y)) / 5
          if (lvl <= 0) continue
          const o = (y * w + x) * 4, a = Math.min(0.6, lvl * 0.55)
          img.data[o] += (col[0] - img.data[o]) * a
          img.data[o + 1] += (col[1] - img.data[o + 1]) * a
          img.data[o + 2] += (col[2] - img.data[o + 2]) * a
        }
      }
    }
    blob(w * 0.18, h * 0.88, w * 0.5, h * 0.4, [255, 92, 172], 0.85)    // розовое марево внизу слева
    blob(w * 0.5, -h * 0.05, w * 0.6, h * 0.5, [64, 232, 230], 0.8)      // бирюзовый свет сверху
    blob(w * 0.9, h * 0.6, w * 0.4, h * 0.45, [160, 100, 255], 0.55)     // фиолетовое справа
    g.putImageData(img, 0, 0)

    // планета с кольцом, видимая сквозь толщу воды
    const pr = clamp(Math.round(Math.min(w, h) * 0.1), 12, 34)
    const pcx = Math.round(w * 0.82), pcy = Math.round(h * 0.17)
    g.globalAlpha = 0.55
    const ring = (front: boolean) => {
      const rx = pr * 1.95, ry = pr * 0.42
      for (let x = -rx; x <= rx; x++) {
        const k = Math.sqrt(1 - (x / rx) ** 2)
        const y = (front ? 1 : -1) * ry * k
        g.fillStyle = 'rgb(255,205,235)'; g.fillRect(Math.round(pcx + x), Math.round(pcy + y), 1, 2)
        g.fillStyle = 'rgb(255,140,200)'; g.fillRect(Math.round(pcx + x), Math.round(pcy + y) + 2, 1, 1)
      }
    }
    ring(false)
    for (let y = -pr; y <= pr; y++) {
      for (let x = -pr; x <= pr; x++) {
        if (x * x + y * y > pr * pr) continue
        const nx = x / pr, ny = y / pr
        const band = Math.sin(ny * 7 + 0.6 * Math.sin(nx * 3)) * 0.5 + 0.5
        let col = mix([255, 120, 190], [124, 84, 224], band)
        const s = 0.55 - (nx * 0.55 + ny * 0.45) * 0.5 + (bay(x + pcx, y + pcy) - 0.5) * 0.35
        col = s < 0.34 ? mul(col, 0.4) : s < 0.62 ? mul(col, 0.74) : col
        g.fillStyle = css(col); g.fillRect(pcx + x, pcy + y, 1, 1)
      }
    }
    ring(true)
    g.fillStyle = 'rgb(210,190,255)'
    const mr = Math.max(2, Math.round(pr * 0.14)), mx = Math.round(w * 0.64), my = Math.round(h * 0.11)
    for (let y = -mr; y <= mr; y++) for (let x = -mr; x <= mr; x++) if (x * x + y * y <= mr * mr) g.fillRect(mx + x, my + y, 1, 1)
    g.globalAlpha = 1

    // морское дно
    const base = h * 0.89
    this.floor = new Int16Array(w)
    for (let x = 0; x < w; x++) this.floor[x] = Math.round(base + 2.6 * Math.sin(x * 0.045) + 1.8 * Math.sin(x * 0.11 + 1.3) + 1.1 * Math.sin(x * 0.27))

    // руины: две дальности + огромное кольцо-врата, наполовину ушедшее в ил
    const column = (x0: number, floorY: number, wd: number, ht: number, col: string, cap: boolean) => {
      g.fillStyle = col
      for (let i = 0; i < wd; i++) g.fillRect(x0 + i, floorY - ht + ((i * 7 + ht) % 3), 1, ht + 4)
      if (cap) g.fillRect(x0 - 1, floorY - ht - 1, wd + 2, 2)
    }
    const arch = (x0: number, floorY: number, span: number, ht: number, col: string) => {
      column(x0, floorY, 4, ht, col, true); column(x0 + span, floorY, 4, ht, col, true)
      g.fillStyle = col
      for (let x = 0; x <= span + 4; x++) {
        const k = Math.sqrt(Math.max(0, 1 - ((x - (span + 4) / 2) / ((span + 4) / 2)) ** 2))
        g.fillRect(x0 + x, Math.round(floorY - ht - 4 * k), 1, 3)
      }
    }
    const gate = (cx: number, cy: number, R: number, col: string, rune: string) => {
      for (let a = 0; a < Math.PI * 2; a += 0.02) {
        for (let t = 0; t < 3; t++) { g.fillStyle = col; g.fillRect(Math.round(cx + Math.cos(a) * (R - t)), Math.round(cy + Math.sin(a) * (R - t)), 1, 1) }
      }
      g.fillStyle = rune
      for (let k = 0; k < 14; k++) { const a = (k / 14) * Math.PI * 2; g.fillRect(Math.round(cx + Math.cos(a) * (R - 1)), Math.round(cy + Math.sin(a) * (R - 1)), 1, 1) }
    }
    const far = 'rgba(52,38,140,0.55)', near = 'rgba(30,18,92,0.85)'
    gate(Math.round(w * 0.33), Math.round(h * 0.7), Math.round(Math.min(w, h) * 0.17), far, 'rgba(120,255,240,0.55)')
    for (let i = 0; i < Math.max(3, Math.round(w / 70)); i++) column(Math.round(rnd() * w), Math.round(h * 0.84), 3 + Math.floor(rnd() * 3), 12 + Math.floor(rnd() * 34), far, rnd() > 0.4)
    arch(Math.round(w * 0.62), Math.round(h * 0.85), Math.round(w * 0.09), Math.round(h * 0.2), far)
    for (let i = 0; i < Math.max(2, Math.round(w / 110)); i++) column(Math.round(rnd() * w), Math.round(h * 0.9), 4 + Math.floor(rnd() * 3), 8 + Math.floor(rnd() * 24), near, rnd() > 0.5)
    arch(Math.round(w * 0.06), Math.round(h * 0.9), Math.round(w * 0.07), Math.round(h * 0.17), near)

    // дно поверх руин
    for (let x = 0; x < w; x++) {
      const top = this.floor[x]
      for (let y = top; y < h; y++) {
        const t = (y - top) / Math.max(1, h - top)
        const lvl = clamp(Math.floor(t * 5 + bay(x, y)), 0, 5) / 5
        g.fillStyle = css(mix([46, 26, 108], [12, 6, 38], lvl))
        g.fillRect(x, y, 1, 1)
      }
      g.fillStyle = 'rgba(190,120,255,0.5)'; g.fillRect(x, top, 1, 1)
      if (rnd() < 0.08) { g.fillStyle = 'rgba(140,200,255,0.22)'; g.fillRect(x, top + 1 + Math.floor(rnd() * 5), 1, 1) }
    }
    this.bg = c

    // виньетка (затемнение по краям, с дизерингом)
    const v = mk(w, h), vg = v.getContext('2d')!
    const vi = vg.createImageData(w, h)
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const d = Math.hypot((x / w - 0.5) * 1.15, (y / h - 0.5) * 1.3)
        const val = Math.pow(clamp((d - 0.42) / 0.5, 0, 1), 1.4) * 0.85
        const lvl = Math.floor(val * 6 + bay(x, y)) / 6
        const o = (y * w + x) * 4
        vi.data[o] = 6; vi.data[o + 1] = 3; vi.data[o + 2] = 24; vi.data[o + 3] = Math.round(clamp(lvl, 0, 1) * 215)
      }
    }
    vg.putImageData(vi, 0, 0)
    this.vig = v
  }

  /** Живность и растения — раскладываются заново при изменении размера. */
  private populate() {
    const { w, h } = this
    if (w < 8) return
    const rnd = mulberry32(99)
    const NEON: RGB[] = [[255, 110, 190], [160, 110, 255], [70, 240, 225], [255, 150, 220]]
    this.jellies = Array.from({ length: Math.max(3, Math.round(w / 90)) }, (_, i) => ({
      x: rnd() * w, y: h * (0.1 + rnd() * 0.5), vx: (rnd() - 0.5) * 3, size: i % 3 === 0 ? 1.4 : 1, ph: rnd() * 6, c: NEON[i % NEON.length],
      a: i % 3 === 0 ? 0.75 : 0.4, len: 9 + Math.floor(rnd() * 8),
    }))
    const fishCols = ['#64f0e6', '#ff8fd0', '#a98bff', '#7fd0ff']
    this.fish = []
    for (let s = 0; s < 3; s++) {
      const cy = h * (0.22 + s * 0.2), cx = rnd() * w, v = (s % 2 ? -1 : 1) * (7 + s * 2.5)
      for (let i = 0; i < 6; i++) this.fish.push({ x: cx + (rnd() - 0.5) * 36, y: cy + (rnd() - 0.5) * 12, v: v * (0.9 + rnd() * 0.25), ph: rnd() * 6, c: fishCols[s % fishCols.length], amp: 1 + rnd() * 2 })
    }
    this.kelp = []
    const tips: RGB[] = [[255, 120, 200], [90, 250, 230], [190, 140, 255]]
    for (let x = 4; x < w; x += 7 + Math.floor(rnd() * 6)) {
      this.kelp.push({ x, h: 8 + Math.floor(rnd() * 22), ph: rnd() * 6, c: mix([40, 190, 190], [120, 70, 200], rnd()), tip: tips[Math.floor(rnd() * 3)], front: false })
    }
    const edge = (x0: number, dir: number) => {
      for (let i = 0; i < 5; i++) this.kelp.push({ x: x0 + dir * i * 5 + Math.floor(rnd() * 3), h: 34 + Math.floor(rnd() * 34), ph: rnd() * 6, c: [22, 14, 70], tip: tips[i % 3], front: true })
    }
    edge(3, 1); edge(w - 4, -1)
    this.lights = Array.from({ length: Math.max(8, Math.round(w / 28)) }, () => {
      const x = Math.floor(rnd() * w)
      return { x, y: 0, c: NEON[Math.floor(rnd() * NEON.length)], ph: rnd() * 6, r: rnd() > 0.7 ? 2 : 1 }
    })
    this.plankton = Array.from({ length: Math.round(w * h / 900) }, () => ({ x: rnd() * w, y: rnd() * h, v: 1.5 + rnd() * 3, ph: rnd() * 6 }))
    this.vents = [Math.round(w * 0.12), Math.round(w * 0.47), Math.round(w * 0.9)]
    this.packets = []; this.sparks = []; this.bubbles = []
  }

  private rebuildLinks() {
    const l = this.layout
    this.links = []
    this.packets = []
    if (!l) return
    for (const k of l.links) {
      const A = l.pos[k.from], B = l.pos[k.to]
      if (!A || !B) continue
      const pts = linkPoints(A, B, l.w)
      this.links.push({ a: k.from, b: k.to, pts, acc: Math.random(), burst: 0, bAcc: 0 })
    }
  }

  /* ───────── логика кадра ───────── */
  private update(dt: number) {
    if (!this.layout || dt === 0) { this.stats.inFlight = this.packets.length; return }
    this.t += dt
    const L = this.layout

    for (let i = 0; i < this.links.length; i++) {
      const l = this.links[i]
      const A = this.agents.get(l.a), B = this.agents.get(l.b)
      if (!A || !B) continue
      if (A.mood === 'work' && this.packets.length < 70) {
        l.acc += (0.55 + (B.mood === 'work' ? 0.35 : 0) + Math.min(0.5, A.backlog / 60)) * dt
        while (l.acc >= 1) { l.acc -= 1; this.packets.push({ l: i, t: 0, v: 0.26 + Math.random() * 0.14, big: false }) }
      }
      if (l.burst > 0) {
        l.bAcc += dt
        if (l.bAcc > 0.2) { l.bAcc = 0; l.burst--; this.packets.push({ l: i, t: 0, v: 0.32, big: true }) }
      }
    }

    for (let i = this.packets.length - 1; i >= 0; i--) {
      const p = this.packets[i]
      p.t += p.v * dt
      if (p.t >= 1) {
        const l = this.links[p.l]
        const B = this.agents.get(l.b)
        if (B) B.pulse = 1
        const [x, y] = l.pts[l.pts.length - 1]
        const col = this.agents.get(l.a)?.rgb ?? [255, 255, 255]
        for (let k = 0; k < (p.big ? 9 : 5); k++) {
          const a = Math.random() * Math.PI * 2, s = 6 + Math.random() * 14
          this.sparks.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s - 4, life: 0.5, max: 0.5, c: col })
        }
        this.stats.total++
        this.packets.splice(i, 1)
      }
    }
    this.stats.inFlight = this.packets.length

    for (let i = this.sparks.length - 1; i >= 0; i--) {
      const s = this.sparks[i]
      s.life -= dt; s.x += s.vx * dt; s.y += s.vy * dt; s.vy += 10 * dt
      if (s.life <= 0) this.sparks.splice(i, 1)
    }

    for (const a of this.agents.values()) {
      a.pulse = Math.max(0, a.pulse - dt * 1.6)
      const p = L.pos[a.id]
      if (a.mood === 'work' && p) {
        a.bubbleAcc += dt
        if (a.bubbleAcc > 0.4) { a.bubbleAcc = 0; this.bubbles.push({ x: p.x + (Math.random() - 0.5) * 4, y: p.y - 14, vy: 9 + Math.random() * 5, ph: Math.random() * 6 }) }
      }
    }
    this.ventAcc += dt
    if (this.ventAcc > 0.5) {
      this.ventAcc = 0
      const vx = this.vents[Math.floor(Math.random() * this.vents.length)]
      if (vx != null) this.bubbles.push({ x: vx + (Math.random() - 0.5) * 3, y: (this.floor[clamp(vx, 0, this.w - 1)] || this.h * 0.9) - 1, vy: 6 + Math.random() * 6, ph: Math.random() * 6 })
    }
    for (let i = this.bubbles.length - 1; i >= 0; i--) {
      const b = this.bubbles[i]
      b.y -= b.vy * dt
      if (b.y < -3) this.bubbles.splice(i, 1)
    }
    for (const j of this.jellies) {
      j.x += j.vx * dt
      j.y += Math.sin(this.t * 0.5 + j.ph) * 3 * dt - 1.6 * dt
      if (j.y < -20) { j.y = this.h * 0.8; j.x = Math.random() * this.w }
      if (j.x < -20) j.x = this.w + 10
      if (j.x > this.w + 20) j.x = -10
    }
    for (const f of this.fish) {
      f.x += f.v * dt
      if (f.v > 0 && f.x > this.w + 8) f.x = -8
      if (f.v < 0 && f.x < -8) f.x = this.w + 8
    }
    for (const p of this.plankton) {
      p.y -= p.v * dt * 0.6
      if (p.y < 0) { p.y = this.h; p.x = Math.random() * this.w }
    }
  }

  /* ───────── рисование ───────── */
  private r(x: number, y: number, w = 1, h = 1) { this.g.fillRect(Math.round(x), Math.round(y), w, h) }

  private pointAt(pts: [number, number][], t: number): [number, number] {
    const f = clamp(t, 0, 1) * (pts.length - 1), i = Math.floor(f), k = f - i
    const a = pts[i], b = pts[Math.min(pts.length - 1, i + 1)]
    return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k]
  }

  private disc(cx: number, cy: number, r: number, col: RGB, a: number) {
    const g = this.g
    g.fillStyle = css(col, a)
    for (let y = -r; y <= r; y++) {
      const half = Math.round(Math.sqrt(r * r - y * y))
      g.fillRect(Math.round(cx) - half, Math.round(cy) + y, half * 2 + 1, 1)
    }
  }

  private draw() {
    const g = this.g
    if (!this.bg || !this.layout) return
    g.imageSmoothingEnabled = false
    g.globalAlpha = 1
    g.drawImage(this.bg, 0, 0)
    const t = this.t, { w, h } = this

    // рябь поверхности
    g.fillStyle = 'rgba(200,255,255,0.14)'
    for (let i = 0; i < 6; i++) { const y = 1 + (i % 3) * 2; this.r(((i * 61 + t * (6 + i)) % (w + 30)) - 15, y, 10 + (i % 3) * 6, 1) }

    // лучи света сквозь воду
    g.globalCompositeOperation = 'lighter'
    for (let i = 0; i < 5; i++) {
      const x0 = (i + 0.5) * (w / 5) + Math.sin(t * 0.18 + i * 1.7) * 14, slope = 0.32 + (i % 2) * 0.1, wd = 6 + (i % 3) * 5
      g.fillStyle = `rgba(110,225,255,${0.035 + (i % 2) * 0.012})`
      for (let y = 0; y < h * 0.9; y += 1) g.fillRect(Math.round(x0 + y * slope), y, Math.round(wd * (1 + y / h * 0.9)), 1)
    }
    g.globalCompositeOperation = 'source-over'

    this.drawFauna(false)
    this.drawKelp(false)
    this.drawLinks()
    this.drawAgents()
    this.drawKelp(true)
    this.drawFauna(true)

    // пузыри, искры, планктон
    for (const p of this.plankton) {
      const a = 0.25 + 0.35 * (0.5 + 0.5 * Math.sin(t * 1.6 + p.ph))
      g.fillStyle = `rgba(190,240,255,${a})`
      this.r(p.x + Math.sin(t * 0.4 + p.ph) * 2, p.y, 1, 1)
    }
    for (const b of this.bubbles) {
      g.fillStyle = 'rgba(210,245,255,0.75)'
      const bx = b.x + Math.sin(t * 2 + b.ph) * 1.2
      this.r(bx, b.y, 1, 1)
      g.fillStyle = 'rgba(210,245,255,0.3)'
      this.r(bx - 1, b.y, 3, 1); this.r(bx, b.y - 1, 1, 3)
    }
    for (const s of this.sparks) {
      g.fillStyle = css(s.c, clamp(s.life / s.max, 0, 1))
      this.r(s.x, s.y, 1, 1)
    }

    if (this.vig) g.drawImage(this.vig, 0, 0)
  }

  private drawFauna(front: boolean) {
    const g = this.g, t = this.t
    if (!front) {
      for (const f of this.fish) {
        const y = f.y + Math.sin(t * 1.3 + f.ph) * f.amp
        drawFish(g, f.x, y, f.v > 0 ? 1 : -1, Math.floor(t * 6 + f.ph) % 2, f.c, '#10123a')
      }
    }
    for (const j of this.jellies) {
      if ((j.size > 1) !== front) continue
      const pulse = 1 + 0.16 * Math.sin(t * 2.2 + j.ph)
      const widths = [3, 5, 6, 7, 7, 6]
      for (let r = 0; r < widths.length; r++) {
        const wd = Math.round(widths[r] * j.size * pulse)
        g.fillStyle = css(mix(j.c, [255, 255, 255], r === 0 ? 0.5 : 0), j.a * (r === 0 ? 1 : 0.75))
        this.r(j.x - wd / 2, j.y + r * j.size, wd, Math.max(1, Math.round(j.size)))
      }
      const ty = j.y + widths.length * j.size
      for (let k = -2; k <= 2; k++) {
        for (let s = 0; s < j.len; s++) {
          g.fillStyle = css(j.c, j.a * (0.55 - (s / j.len) * 0.5))
          this.r(j.x + k * 1.4 * j.size + Math.sin(t * 2 + s * 0.45 + k) * 1.6, ty + s, 1, 1)
        }
      }
    }
  }

  private drawKelp(front: boolean) {
    const g = this.g, t = this.t
    for (const k of this.kelp) {
      if (k.front !== front) continue
      const fy = this.floor[clamp(k.x, 0, this.w - 1)]
      for (let s = 0; s < k.h; s++) {
        const sway = Math.sin(t * 1.05 + k.ph + s * 0.13) * (s / k.h) * 3.6
        g.fillStyle = css(k.c, front ? 1 : 0.85)
        this.r(k.x + sway, fy - s, s < k.h * 0.45 ? 2 : 1, 1)
      }
      const tipx = k.x + Math.sin(t * 1.05 + k.ph + k.h * 0.13) * 3.6
      const a = 0.55 + 0.45 * Math.sin(t * 2 + k.ph)
      g.fillStyle = css(k.tip, 0.25 * a); this.r(tipx - 1, fy - k.h - 1, 4, 4)
      g.fillStyle = css(k.tip, a); this.r(tipx, fy - k.h, 2, 2)
    }
    if (!front) {
      for (const l of this.lights) {
        const fy = this.floor[clamp(l.x, 0, this.w - 1)] - 2
        const a = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(t * 1.4 + l.ph))
        g.fillStyle = css(l.c, 0.18 * a); this.r(l.x - 1, fy - 1, 3 + l.r, 3 + l.r)
        g.fillStyle = css(l.c, a); this.r(l.x, fy, l.r, l.r)
      }
    }
  }

  private drawLinks() {
    const g = this.g, t = this.t
    for (const l of this.links) {
      const A = this.agents.get(l.a), B = this.agents.get(l.b)
      if (!A || !B) continue
      const active = A.mood === 'work'
      const c = mix(A.rgb, B.rgb, 0.5)
      const shift = Math.floor(t * 12)
      for (let i = 0; i < l.pts.length; i++) {
        const [x, y] = l.pts[i]
        if (active) {
          g.fillStyle = css(c, 0.07); if (i % 3 === 0) this.r(x - 1, y - 1, 3, 3)
          g.fillStyle = css(c, (i + shift) % 7 < 3 ? 0.85 : 0.38)
          this.r(x, y)
        } else if (i % 3 === 0) {
          g.fillStyle = css(c, 0.34)
          this.r(x, y)
        }
      }
    }
    // стрелка у приёмника: видно, в какую сторону идут данные
    for (const l of this.links) {
      const A = this.agents.get(l.a), B = this.agents.get(l.b)
      if (!A || !B) continue
      const n = l.pts.length
      const [tx, ty] = l.pts[Math.max(0, n - 5)], [px, py] = l.pts[Math.max(0, n - 9)]
      const dl = Math.hypot(tx - px, ty - py) || 1
      const ux = (tx - px) / dl, uy = (ty - py) / dl
      g.fillStyle = css(mix(A.rgb, [255, 255, 255], 0.4), A.mood === 'work' ? 0.95 : 0.6)
      for (const side of [-1, 1]) {
        for (let k = 1; k <= 3; k++) this.r(tx - ux * k * 1.2 - uy * side * k * 0.9, ty - uy * k * 1.2 + ux * side * k * 0.9)
      }
      this.r(tx, ty)
    }

    for (const p of this.packets) {
      const l = this.links[p.l]
      const A = this.agents.get(l.a)
      const col = A?.rgb ?? [255, 255, 255]
      for (let k = 6; k >= 1; k--) {
        const [tx, ty] = this.pointAt(l.pts, p.t - k * 0.02)
        g.fillStyle = css(col, 0.5 - k * 0.07); this.r(tx, ty)
      }
      const [x, y] = this.pointAt(l.pts, p.t)
      const s = p.big ? 4 : 3
      g.fillStyle = css(col, 0.28); this.r(x - s, y - s, s * 2 + 1, s * 2 + 1)
      g.fillStyle = css(mix(col, [255, 255, 255], 0.7)); this.r(x - (s - 2), y - (s - 2), s - 1, s - 1)
      if (p.big) { g.fillStyle = css(col); this.r(x - 1, y - 1, 1, 1) }
    }
  }

  private drawAgents() {
    if (!this.layout) return
    const order = [...this.agents.values()].filter(a => this.layout!.pos[a.id]).sort((a, b) => this.layout!.pos[a.id].y - this.layout!.pos[b.id].y)
    for (const a of order) this.drawAgent(a, this.layout.pos[a.id])
  }

  private drawAgent(a: AgentRT, p: { x: number; y: number }) {
    const g = this.g, t = this.t
    const x = p.x, y = p.y
    const work = a.mood === 'work', sleep = a.mood === 'sleep', err = a.mood === 'error'
    const ph = a.seed

    // постамент
    const pedRows: [number, number, string][] = [[17, 0, 'rgb(98,84,214)'], [21, 1, 'rgb(62,50,156)'], [19, 2, 'rgb(38,29,104)'], [13, 3, 'rgb(22,16,70)']]
    for (const [wd, dy, col] of pedRows) { g.fillStyle = col; this.r(x - Math.floor(wd / 2), y + dy, wd, 1) }
    const glowA = work ? 0.45 + 0.25 * Math.sin(t * 5 + ph) : sleep ? 0.06 : 0.2 + 0.08 * Math.sin(t * 1.6 + ph)
    g.fillStyle = css(err ? [255, 80, 90] : a.rgb, glowA); this.r(x - 7, y + 4, 15, 1); this.r(x - 4, y + 5, 9, 1)

    // свечение вокруг работающего агента
    if (work) {
      this.disc(x, y - 8, 17, a.rgb, 0.06 + 0.03 * Math.sin(t * 4 + ph))
      this.disc(x, y - 8, 11, a.rgb, 0.08)
    }
    if (a.pulse > 0) {                                   // кольцо «получил данные»
      const rr = Math.round(3 + (1 - a.pulse) * 12)
      g.fillStyle = css(a.rgb, a.pulse * 0.8)
      for (let k = 0; k < 28; k++) { const ang = (k / 28) * Math.PI * 2; this.r(x + Math.cos(ang) * rr, y - 18 + Math.sin(ang) * rr, 1, 1) }
    }

    // голографический экран
    const side = x > this.w - 34 ? -1 : 1
    const sx = side > 0 ? x + 9 : x - 22, sy = y - 17
    g.fillStyle = 'rgba(10,8,44,0.72)'; this.r(sx, sy, 14, 12)
    g.fillStyle = css(err ? [255, 90, 100] : a.rgb, sleep ? 0.3 : 0.95)
    this.r(sx, sy, 14, 1); this.r(sx, sy + 11, 14, 1); this.r(sx, sy, 1, 12); this.r(sx + 13, sy, 1, 12)
    if (work) {
      const tick = Math.floor(t * 7)
      for (let i = 0; i < 4; i++) {
        const len = 3 + ((tick * 7 + i * 5 + Math.floor(ph)) % 9)
        g.fillStyle = css(a.rgb, 0.9); this.r(sx + 2, sy + 2 + i * 2, len, 1)
      }
      g.fillStyle = css([255, 255, 255], 0.9); this.r(sx + 2, sy + 10, Math.round(10 * clamp(a.progress / 100, 0, 1)), 1)
    } else if (err) {
      drawGlyph(g, GLYPH_BANG, sx + 6, sy + 3, 'rgba(255,110,120,0.95)')
    } else if (!sleep) {
      g.fillStyle = css(a.rgb, 0.35)
      for (let i = 0; i < 3; i++) this.r(sx + 2, sy + 3 + i * 2, 4 + i * 2, 1)
      if (Math.floor(t * 1.5) % 2 === 0) { g.fillStyle = css(a.rgb, 0.9); this.r(sx + 2, sy + 9, 2, 1) }
    }

    // очередь: стопка ящиков слева
    const crates = a.backlog > 0 ? Math.min(5, Math.ceil(Math.log2(a.backlog + 1))) : 0
    for (let i = 0; i < crates; i++) {
      g.fillStyle = css(mul(a.rgb, 0.85)); this.r(x - 15, y - 2 - i * 3, 3, 2)
      g.fillStyle = css(mix(a.rgb, [255, 255, 255], 0.5)); this.r(x - 15, y - 2 - i * 3, 3, 1)
    }

    // сам агент
    let kind: SpriteKind = 'idle'
    let dx = 0, dy = 0
    if (work) { kind = Math.floor(t * 5.5 + ph) % 2 ? 'w0' : 'w1' }
    else if (sleep) dy = 1 + (Math.sin(t * 0.9 + ph) > 0.5 ? 1 : 0)
    else dy = Math.sin(t * 1.6 + ph) > 0.4 ? -1 : 0
    if (err) dx = Math.floor(t * 14) % 2 ? 1 : -1
    const spr = getSprite(a.hex, kind, sleep)
    g.drawImage(spr, Math.round(x - Math.floor(SPR_W / 2) + dx), Math.round(y - SPR_H + dy))

    // тонкая «связь с сетью»: узел над головой
    const node = Math.round(y - 19)
    const na = work ? 0.9 : sleep ? 0.25 : 0.55
    g.fillStyle = css(a.rgb, na * 0.3); this.r(x - 2, node - 1, 5, 3); this.r(x - 1, node - 2, 3, 5)
    g.fillStyle = css(mix(a.rgb, [255, 255, 255], 0.5), na); this.r(x, node - 1, 1, 3); this.r(x - 1, node, 3, 1)

    // реплика над головой
    if (work || err) {
      const bx = x + 6, by = y - 31
      g.fillStyle = 'rgba(244,250,255,0.92)'
      this.r(bx + 1, by, 11, 7); this.r(bx, by + 1, 13, 5); this.r(bx + 3, by + 7, 2, 1)
      if (err) drawGlyph(g, GLYPH_BANG, bx + 6, by + 1, 'rgb(220,50,80)')
      else for (let i = 0; i < 3; i++) {
        g.fillStyle = css(mul(a.rgb, 0.7), 0.35 + 0.65 * (Math.floor(t * 3) % 3 === i ? 1 : 0))
        this.r(bx + 3 + i * 3, by + 3, 2, 2)
      }
    }
    if (sleep) {
      for (let k = 0; k < 2; k++) {
        const rise = (t * 5 + k * 8) % 16
        drawGlyph(g, GLYPH_Z, x + 6 + k * 4, y - 22 - rise, `rgba(190,215,255,${clamp(1 - rise / 16, 0, 1) * 0.85})`)
      }
    }

    // выбор: уголки-скобки
    if (this.selected === a.id || this.hover === a.id) {
      const on = this.selected === a.id ? 1 : 0.55
      g.fillStyle = `rgba(255,255,255,${on * (this.selected === a.id ? 0.55 + 0.45 * Math.abs(Math.sin(t * 4)) : 0.8)})`
      const x0 = x - 15, x1 = x + 15, y0 = y - 24, y1 = y + 7
      for (const [cx, cy, sx2, sy2] of [[x0, y0, 1, 1], [x1, y0, -1, 1], [x0, y1, 1, -1], [x1, y1, -1, -1]] as const) {
        this.r(cx, cy, 4 * sx2 || 1, 1); this.r(cx, cy, 1, 4 * sy2)
      }
    }
  }
}
