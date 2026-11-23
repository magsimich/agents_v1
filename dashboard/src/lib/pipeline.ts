/** Какие агенты связаны в одну цепочку income-agent. Нужно и сцене (нити), и запуску «одним нажатием». */
export const PIPE_KEYS = ['collector', 'analyst', 'fit', 'researcher', 'courier']

/** Вспомогательные агенты демо-набора: [откуда → куда] идут данные. */
export const KNOWN_LINKS: Record<string, [string, string]> = {
  'a-scout': ['a-scout', 'a-collector'],
  'a-tuner': ['a-tuner', 'a-fit'],
  'a-digest': ['a-researcher', 'a-digest'],
}

interface Ref { id: string; real?: string }

/**
 * Все агенты, которые нужны для работы цепочки вместе с `id`.
 * Если `id` не входит в цепочку (пользовательский агент) — только он сам.
 */
export function groupOf(agents: Ref[], id: string): string[] {
  const ids = new Set(agents.map(a => a.id))
  const group = new Set(agents.filter(a => a.real && PIPE_KEYS.includes(a.real)).map(a => a.id))
  for (const [aid, [from, to]] of Object.entries(KNOWN_LINKS)) {
    if (ids.has(aid) && ids.has(from) && ids.has(to)) group.add(aid)
  }
  return group.has(id) ? agents.filter(a => group.has(a.id)).map(a => a.id) : [id]
}
