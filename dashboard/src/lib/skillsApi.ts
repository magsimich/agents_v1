/** Клиент API скиллов и документов (api.py). */
import { call } from './cardsApi'

export type RunStatus = 'queued' | 'running' | 'done' | 'failed'
export type Trigger = 'manual' | 'interval' | 'after_report'

export interface StepLog { n: number; action: string; ok: boolean; url?: string; error?: string; chars?: number }
export interface SkillRun {
  id: number; status: RunStatus; trigger: string; summary: string | null; error: string | null
  created_at: string | null; started_at: string | null; finished_at: string | null; log?: StepLog[]
}
export interface SkillInfo {
  name: string; title: string; description: string; tools: string[]; hosts: string[]
  trigger: Trigger; every_minutes: number; after: string; max_steps: number; enabled: boolean
  stats: { runs: number; done: number; failed: number; open: number; running: number; docs: number; last_finished: string | null }
  last_run: SkillRun | null
  body?: string; raw?: string; runs?: SkillRun[]
}
export interface DocInfo { id: number; skill: string; run_id: number | null; title: string; path: string; created_at: string; preview: string }
export interface DocFull { id: number; skill: string; run_id: number | null; title: string; markdown: string; path: string; created_at: string }

export const listSkills = () => call<{ skills: SkillInfo[] }>('/api/skills').then(r => r.skills)
export const getSkill = (name: string) => call<SkillInfo>(`/api/skills/${name}`)
const post = (path: string, body: unknown) =>
  call<any>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
export const uploadSkill = (content: string) => post('/api/skills', { content }) as Promise<SkillInfo>
export const skillAction = (name: string, action: 'enable' | 'disable' | 'run' | 'delete', input?: string) =>
  post(`/api/skills/${name}/action`, input ? { action, input } : { action })
export const listDocuments = () => call<{ documents: DocInfo[] }>('/api/documents').then(r => r.documents)
export const getDocument = (id: number) => call<DocFull>(`/api/documents/${id}`)
export const deleteDocument = (id: number) => post(`/api/documents/${id}/action`, { action: 'delete' })

/** Шаблон нового скилла: безопасный, только чтение одного API и сохранение заметки. */
export const SKILL_TEMPLATE = `---
name: my-skill
title: Мой скилл
description: Что делает скилл одной фразой
tools: get_json, save_document     # fetch_url (читать страницы), get_json (читать API), save_document (создавать документы)
hosts: api.example.com             # на какие сайты можно ходить; без этого сеть закрыта
trigger: manual                    # manual | interval | after_report
# every_minutes: 120               # для trigger: interval
# after: courier                   # от какого агента рисовать нить на сцене
max_steps: 6
---
Опиши, что нужно сделать, по шагам.

1. Вызови get_json по адресу https://api.example.com/data
2. Выбери самое важное.
3. Сохрани документ через save_document: заголовок и короткий текст по пунктам.
4. Заверши запуск.

Цифры бери только из ответов, ничего не выдумывай.
`
