/** Клиент аналитики (api.py → analytics.py): настоящие данные из seen.db. */
import { call } from './cardsApi'

export interface FunnelStep { key: string; label: string; value: number }
export interface DayRow { day: string; items: number; ideas: number; reports: number; positive: number; negative: number; tokens: number; runs: number }
export interface SourceRow {
  source: string; items: number; ideas: number; passed: number; reported: number; up: number; work: number; down: number; miss: number
  rated: number; positive: number; quality: number | null
}
export interface FitBucket { label: string; reports: number; rated: number; positive: number; negative: number; quality: number | null }
export interface UsageRow { label: string; name: string; calls: number; input: number; output: number; cached: number; estimated: boolean }
export interface SkillRow { skill: string; runs: number; done: number; failed: number; docs: number }
export interface Insight { level: 'info' | 'good' | 'warn'; text: string }
export interface Analytics {
  days: number; generated_at: string
  totals: { ideas: number; reported: number; rated: number; positive: number; negative: number; quality: number | null; tokens: number; unrated: number }
  funnel: FunnelStep[]; timeline: DayRow[]; sources: SourceRow[]; fit_buckets: FitBucket[]; usage: UsageRow[]; skills: SkillRow[]
  cards: { inbox: number; deep: number; archive: number; deep_done: number; deep_failed: number; swiped_left: number; swiped_right: number }
  insights: Insight[]
}

export const getAnalytics = (days: number) => call<Analytics>(`/api/analytics?days=${days}`)
