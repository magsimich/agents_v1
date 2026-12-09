/** Какие агенты связаны в одну цепочку income-agent. Нужно и сцене (нити), и запуску «одним нажатием». */
export const PIPE_KEYS = ['collector', 'analyst', 'fit', 'researcher', 'courier']

/** Вспомогательные агенты демо-набора: [откуда → куда] идут данные. */
export const KNOWN_LINKS: Record<string, [string, string]> = {
  'a-scout': ['a-scout', 'a-collector'],
  'a-tuner': ['a-tuner', 'a-fit'],
  'a-digest': ['a-researcher', 'a-digest'],
}

interface Ref { id: string; real?: string }
export interface LinkDef { from: string; to: string }

/**
 * Все агенты, которые нужны для работы цепочки вместе с `id`.
 * Если схему связей меняли вручную (`links`), цепочка — это всё, что с агентом соединено (в любую сторону, хоть через
 * несколько агентов). Иначе — стандартная цепочка income-agent; пользовательский агент вне её запускается один.
 */
export function groupOf(agents: Ref[], id: string, links?: LinkDef[] | null): string[] {
  const ids = new Set(agents.map(a => a.id))
  if (links) {
    const seen = new Set([id])
    const queue = [id]
    while (queue.length) {
      const cur = queue.pop()!
      for (const l of links) {
        const other = l.from === cur ? l.to : l.to === cur ? l.from : null
        if (other && ids.has(other) && !seen.has(other)) { seen.add(other); queue.push(other) }
      }
    }
    return agents.filter(a => seen.has(a.id)).map(a => a.id)
  }
  const group = new Set(agents.filter(a => a.real && PIPE_KEYS.includes(a.real)).map(a => a.id))
  for (const [aid, [from, to]] of Object.entries(KNOWN_LINKS)) {
    if (ids.has(aid) && ids.has(from) && ids.has(to)) group.add(aid)
  }
  return group.has(id) ? agents.filter(a => group.has(a.id)).map(a => a.id) : [id]
}

/** Связи между этапами воронки, которые на самом деле меняют работу агента (зеркало routes.py на сервере). */
export const FUNNEL_ALLOWED: [string, string][] = [
  ['collector', 'analyst'], ['analyst', 'fit'], ['analyst', 'researcher'], ['analyst', 'courier'],
  ['fit', 'researcher'], ['fit', 'courier'], ['researcher', 'courier'],
]
export const isFunnelKey = (k?: string): k is string => !!k && PIPE_KEYS.includes(k)
export const funnelAllowed = (a: string, b: string) => FUNNEL_ALLOWED.some(([x, y]) => x === a && y === b)

/** Связи схемы между этапами воронки в ключах сервера (collector, analyst, ...). Остальные нити (скиллы, помощники) только рисуются. */
export function funnelEdges(agents: Ref[], links: LinkDef[]): [string, string][] {
  const key = new Map(agents.map(a => [a.id, a.real] as const))
  const out: [string, string][] = []
  for (const l of links) {
    const a = key.get(l.from), b = key.get(l.to)
    if (isFunnelKey(a) && isFunnelKey(b) && !out.some(([x, y]) => x === a && y === b)) out.push([a, b])
  }
  return out
}

/** Заменяет на сцене связи между этапами воронки на серверные, остальные нити не трогает. */
export function mergeFunnel(agents: Ref[], links: LinkDef[], server: [string, string][]): LinkDef[] {
  const key = new Map(agents.map(a => [a.id, a.real] as const))
  const idOf = (k: string) => agents.find(a => a.real === k)?.id
  const rest = links.filter(l => !(isFunnelKey(key.get(l.from)) && isFunnelKey(key.get(l.to))))
  const fun: LinkDef[] = []
  for (const [a, b] of server) { const f = idOf(a), t = idOf(b); if (f && t) fun.push({ from: f, to: t }) }
  return [...fun, ...rest]
}

export const sameEdges = (a: [string, string][], b: [string, string][]) =>
  a.length === b.length && a.every(([x, y]) => b.some(([p, q]) => p === x && q === y))
