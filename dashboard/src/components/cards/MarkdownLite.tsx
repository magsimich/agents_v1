import type { ReactNode } from 'react'

/** Очень простой и безопасный показ markdown: заголовки, списки, таблицы, **жирный** и `код`.
 *  Документы пишет нейронка, поэтому HTML и ссылки не рендерим: всё выводится обычным текстом. */
function inline(text: string): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const t = m[0]
    out.push(t.startsWith('**')
      ? <b key={m.index} className="font-semibold text-white">{t.slice(2, -2)}</b>
      : <code key={m.index} className="bg-white/10 px-1 text-[13px] text-cyan-100">{t.slice(1, -1)}</code>)
    last = m.index + t.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

const cells = (line: string) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim())

export default function MarkdownLite({ text }: { text: string }) {
  const lines = text.replace(/\r/g, '').split('\n')
  const blocks: ReactNode[] = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) { i++; continue }
    if (line.trim().startsWith('|')) {                       // таблица
      const rows: string[][] = []
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        if (!/^\|?[\s:|-]+\|?$/.test(lines[i].trim())) rows.push(cells(lines[i]))
        i++
      }
      const [head, ...body] = rows
      blocks.push(
        <div key={i} className="my-3 overflow-x-auto">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead><tr>{head?.map((c, k) => <th key={k} className="border-b border-white/20 px-2 py-1.5 font-medium text-cyan-200">{inline(c)}</th>)}</tr></thead>
            <tbody>{body.map((r, k) => <tr key={k} className="border-b border-white/10">{r.map((c, j) => <td key={j} className="px-2 py-1.5 align-top">{inline(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      )
      continue
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(line)
    if (h) {
      blocks.push(<h4 key={i} className={`mt-4 font-semibold text-white ${h[1].length === 1 ? 'text-[18px]' : 'text-[15px] text-cyan-200'}`}>{inline(h[2])}</h4>)
      i++
      continue
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(line)) {                  // список
      const items: string[] = []
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, '')); i++ }
      blocks.push(<ul key={i} className="my-2 space-y-1">{items.map((t, k) => (
        <li key={k} className="flex gap-2"><i className="mt-[7px] h-1.5 w-1.5 shrink-0 bg-fuchsia-300" /><span>{inline(t)}</span></li>
      ))}</ul>)
      continue
    }
    const para: string[] = []
    while (i < lines.length && lines[i].trim() && !lines[i].trim().startsWith('|') && !/^(#{1,4})\s/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) { para.push(lines[i]); i++ }
    blocks.push(<p key={i} className="my-2 leading-relaxed">{inline(para.join(' '))}</p>)
  }
  return <div className="text-[14px] text-white/90">{blocks}</div>
}
