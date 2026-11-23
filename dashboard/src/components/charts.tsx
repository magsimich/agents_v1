import type { ReactNode } from 'react'

/** Единый тёмный тултип для Recharts. */
export function ChartTooltip({ active, payload, label, fmt }: {
  active?: boolean
  payload?: { name?: string; value?: number | string; color?: string; dataKey?: string }[]
  label?: string
  fmt?: (v: number, name: string) => ReactNode
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-xl border bg-panel/95 px-3 py-2 text-xs shadow-2xl backdrop-blur">
      <p className="mb-1 font-medium text-muted">{label}</p>
      {payload.map((p, i) => (
        <p key={i} className="flex items-center gap-2 py-0.5">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color }} />
          <span className="text-muted">{p.name}</span>
          <span className="ml-auto pl-4 font-medium tabular-nums">{fmt ? fmt(Number(p.value), String(p.name)) : p.value}</span>
        </p>
      ))}
    </div>
  )
}
export const AXIS = { stroke: 'rgb(138 145 165)', fontSize: 11, tickLine: false, axisLine: false } as const
export const GRID = 'rgb(138 145 165 / .12)'
