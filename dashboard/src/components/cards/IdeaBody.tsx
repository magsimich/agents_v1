import type { ReactNode } from 'react'
import { ExternalLink } from 'lucide-react'
import type { Card, PlanT, Src } from '../../lib/cardsApi'

export const pc = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v * 100)}%`)

const linkOf = (sources: Src[] | undefined, id: number) => sources?.find(s => s.id === id)?.url ?? ''

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-5 first:mt-0">
      <h4 className="px-font mb-1.5 text-[8px] uppercase leading-relaxed tracking-wide text-cyan-300/90">{title}</h4>
      <div className="text-[14px] leading-relaxed text-white/90">{children}</div>
    </section>
  )
}

const Bullets = ({ items }: { items: string[] }) => (
  <ul className="space-y-1.5">
    {items.map((t, i) => (
      <li key={i} className="flex gap-2"><i className="mt-[7px] h-1.5 w-1.5 shrink-0 bg-fuchsia-300" /><span>{t}</span></li>
    ))}
  </ul>
)

export function Link({ href, children }: { href: string; children: ReactNode }) {
  if (!href) return <span className="text-white/70">{children}</span>
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" onPointerDownCapture={e => e.stopPropagation()}
      className="inline-flex items-center gap-1 text-cyan-200 underline decoration-dotted underline-offset-2 hover:text-white">
      {children}<ExternalLink size={12} />
    </a>
  )
}

export function Chip({ children, tone = 'cyan' }: { children: ReactNode; tone?: 'cyan' | 'pink' | 'green' | 'amber' | 'red' }) {
  const c = { cyan: 'border-cyan-300/40 text-cyan-100', pink: 'border-fuchsia-300/40 text-fuchsia-100', green: 'border-emerald-300/40 text-emerald-100',
    amber: 'border-amber-300/40 text-amber-100', red: 'border-rose-300/40 text-rose-100' }[tone]
  return <span className={`vt inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap border bg-black/20 px-2 pb-px pt-0.5 text-[16px] leading-tight ${c}`}>{children}</span>
}

/** Заголовок карточки: ниша, главные цифры. */
export function IdeaHeader({ card }: { card: Card }) {
  return (
    <header>
      <h2 className="text-[20px] font-semibold leading-tight text-white sm:text-[22px]">{card.niche}</h2>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        <Chip tone="green">подходит вам {pc(card.fit)}</Chip>
        <Chip>достоверность {pc(card.credibility)}</Chip>
        {card.income && <Chip tone="amber">{card.income}</Chip>}
      </div>
    </header>
  )
}

/** Всё, что мы знаем об идее: суть, оценка «подходит ли вам» (агент 2) и глубокий отчёт (агент 3). */
export function IdeaBody({ card }: { card: Card }) {
  const v = card.verdict, r = card.report
  return (
    <div>
      <Section title="Суть">{card.method}</Section>
      {card.takeaway && <Section title="Вывод">{card.takeaway}</Section>}
      {v?.why && <Section title="Почему это для вас">{v.why}</Section>}
      {v?.adapted && v.adapted.length > 3 && (
        <Section title={`Облегчённая версия под вас${v.adapted_fit != null ? ` · ${pc(v.adapted_fit)}` : ''}`}>{v.adapted}</Section>
      )}
      {v?.payout && <Section title="Как получить деньги">{v.payout}</Section>}
      {r && (
        <>
          <Section title="Итог агента 3">{r.verdict}</Section>
          <Section title="План">
            <ol className="space-y-2">
              {r.steps.map((s, i) => (
                <li key={i} className="flex gap-2.5">
                  <span className="px-font mt-0.5 shrink-0 text-[8px] text-fuchsia-300">{i + 1}</span>
                  <span>{s.step}<span className="vt block text-[16px] leading-tight text-white/55">{s.cost} · {s.time}</span></span>
                </li>
              ))}
            </ol>
          </Section>
          {r.cases.length > 0 && (
            <Section title="Реальные кейсы">
              <ul className="space-y-2">
                {r.cases.map((c, i) => (
                  <li key={i}>{c.what}. <span className="text-white/70">Результат: {c.result}.</span> <Link href={linkOf(r.sources, c.source)}>источник</Link></li>
                ))}
              </ul>
            </Section>
          )}
          <Section title="Бюджет">{r.budget}</Section>
          <Section title="Риски">{r.risks}</Section>
          <Section title="Для вашего региона">{r.local}</Section>
          <Section title="Первое действие">{r.next_action}</Section>
        </>
      )}
      <Section title="Исходный пост">
        <Link href={card.source.url}>{card.source.title || 'открыть'}</Link>
        {card.source.discussion && <span className="ml-3"><Link href={card.source.discussion}>обсуждение</Link></span>}
      </Section>
    </div>
  )
}

/** План запуска от агента 4. */
export function PlanView({ plan }: { plan: PlanT }) {
  return (
    <div>
      <p className="text-[16px] font-medium leading-snug text-cyan-100">{plan.headline}</p>
      <Section title="Проверка спроса за первую неделю"><Bullets items={plan.validation} /></Section>
      <Section title="Что продавать (MVP)">{plan.mvp}</Section>
      <Section title="Первые недели">
        <div className="space-y-3">
          {plan.weeks.map((w, i) => (
            <div key={i} className="border-l-2 border-fuchsia-300/50 pl-3">
              <p className="font-medium text-white">{w.title}</p>
              <div className="mt-1"><Bullets items={w.tasks} /></div>
            </div>
          ))}
        </div>
      </Section>
      <Section title="Цена">{plan.pricing}</Section>
      <Section title="Где искать первых клиентов"><Bullets items={plan.channels} /></Section>
      {plan.competitors.length > 0 && (
        <Section title="Конкуренты из найденных источников">
          <ul className="space-y-1.5">
            {plan.competitors.map((c, i) => (
              <li key={i}><b className="font-medium text-white">{c.name}</b>: {c.note} <Link href={linkOf(plan.sources, c.source)}>источник</Link></li>
            ))}
          </ul>
        </Section>
      )}
      <Section title="Когда продолжать, а когда остановиться">{plan.metrics}</Section>
      <Section title="Риски и как их снизить"><Bullets items={plan.risks} /></Section>
      <Section title="Бюджет первого месяца">{plan.budget}</Section>
      <p className="vt mt-5 text-[15px] leading-tight text-white/45">Цены и цифры оценочные, проверьте их до того, как тратить деньги. Это не финансовый совет.</p>
    </div>
  )
}
