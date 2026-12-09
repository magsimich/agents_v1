/** Клиент схемы связей воронки (api.py, routes.py): то, что здесь сохранено, агент применяет в следующем цикле. */
import { call } from './cardsApi'

export interface PipelineState { links: [string, string][]; custom: boolean; default: [string, string][]; allowed: [string, string][] }

const post = (body: unknown) =>
  call<PipelineState>('/api/pipeline', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const getPipeline = () => call<PipelineState>('/api/pipeline')
export const setPipeline = (links: [string, string][]) => post({ links })
export const resetPipeline = () => post({ reset: true })
