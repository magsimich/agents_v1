/** Пиксельные спрайты «водолазов»-агентов и мелкие глифы. Всё рисуется кодом — картинок не нужно. */

export type RGB = [number, number, number]

/** Неоновые цвета агентов (мягче и «океаничнее», чем в дашборде). */
export const HUE_COLOR: Record<string, string> = {
  blue: '#4f9bff', violet: '#a272ff', cyan: '#3ff0e0', emerald: '#5af2b0', amber: '#ffc46b', rose: '#ff6fb5',
}

export const hexToRgb = (h: string): RGB => {
  const n = parseInt(h.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}
export const mix = (a: RGB, b: RGB, t: number): RGB => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]
export const mul = (a: RGB, k: number): RGB => [a[0] * k, a[1] * k, a[2] * k]
export const css = (c: RGB, a = 1) => `rgba(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])},${a})`

/* Спрайт 11×14. h — обод шлема, g — стекло, f — лицо, e — глаза, m — рот,
   b/d/l/a — костюм (основной/тёмный/светлый/рукава), t — баллон, k — ласты. */
export const SPR_W = 11
export const SPR_H = 14

const TOP = [
  '...hhhhh...',
  '..hgwgggh..',
  '.hgfffffgh.',
  '.hgfefefgh.',
  '.hgfffffgh.',
  '..hgfmfgh..',
  '...hhhhh...',
  '.tdbbbbbd..',
]
const BOTTOM = [
  '..dbb.bbd..',
  '..kkk.kkk..',
  '.kkkk.kkkk.',
]
const ARMS: Record<string, string[]> = {
  idle: ['.tabbllbba.', '.tabbllbba.', '..abbbbba..'],
  w0: ['.tabbllbba.', '.tabfllfba.', '..abbbbba..'],
  w1: ['.tabbllbba.', '.tabbllbba.', '..abfbbfba.'],
}
export type SpriteKind = keyof typeof ARMS

function palette(color: RGB, asleep: boolean): Record<string, RGB> {
  const p: Record<string, RGB> = {
    h: [201, 244, 255], g: [28, 63, 122], w: [255, 255, 255], f: [255, 215, 184], e: [42, 20, 72], m: [216, 96, 127],
    b: color, d: mul(color, 0.55), l: mix(color, [255, 255, 255], 0.55), a: mul(color, 0.78),
    t: [138, 147, 201], k: [44, 33, 96],
  }
  if (asleep) {
    p.e = [190, 128, 104] // закрытые глаза — тёмная черта
    for (const k of Object.keys(p)) p[k] = mix(mul(p[k], 0.6), [26, 32, 96], 0.28)
  }
  return p
}

const cache = new Map<string, HTMLCanvasElement>()

/** Готовый спрайт агента (кэшируется по цвету, кадру и сну). */
export function getSprite(hex: string, kind: SpriteKind, asleep: boolean): HTMLCanvasElement {
  const key = `${hex}|${kind}|${asleep ? 1 : 0}`
  const hit = cache.get(key)
  if (hit) return hit
  const rows = [...TOP, ...ARMS[kind], ...BOTTOM]
  const pal = palette(hexToRgb(hex), asleep)
  const c = document.createElement('canvas')
  c.width = SPR_W
  c.height = SPR_H
  const g = c.getContext('2d')!
  rows.forEach((row, y) => {
    for (let x = 0; x < row.length; x++) {
      const col = pal[row[x]]
      if (!col) continue
      g.fillStyle = css(col)
      g.fillRect(x, y, 1, 1)
    }
  })
  cache.set(key, c)
  return c
}

/* Глифы 3×5 */
export const GLYPH_Z = ['111', '001', '010', '100', '111']
export const GLYPH_BANG = ['1', '1', '1', '0', '1']

export function drawGlyph(g: CanvasRenderingContext2D, glyph: string[], x: number, y: number, color: string) {
  g.fillStyle = color
  glyph.forEach((row, j) => {
    for (let i = 0; i < row.length; i++) if (row[i] === '1') g.fillRect(Math.round(x) + i, Math.round(y) + j, 1, 1)
  })
}

/** Рыбка 6×3: рисуем прямоугольниками, dir = ±1. */
export function drawFish(g: CanvasRenderingContext2D, x: number, y: number, dir: number, wag: number, color: string, eye: string) {
  g.fillStyle = color
  const bx = Math.round(x), by = Math.round(y)
  g.fillRect(bx, by, 4 * dir > 0 ? 4 : -4, 2)            // тело
  const tx = bx + (dir > 0 ? -1 : 1)
  g.fillRect(tx, by - 1 + wag, 1, 1)                      // хвост
  g.fillRect(tx, by + 1 + (wag ? -1 : 0) + (wag ? 1 : 0), 1, 1)
  g.fillStyle = eye
  g.fillRect(bx + (dir > 0 ? 3 : -4), by, 1, 1)           // глаз
}
