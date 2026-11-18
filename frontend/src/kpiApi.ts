import { ApiError } from './auth.ts'

export type KpiDefinition = {
  kpi_id: string
  label: string
  description: string
  format: 'currency' | 'percent' | 'number' | 'text'
}

export type KpiPreferences = {
  available: KpiDefinition[]
  selected: string[]
  resolved: string[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function parsePreferences(value: unknown): KpiPreferences {
  if (!isRecord(value) ||
      !Array.isArray(value.available) || value.available.length < 4 ||
      !value.available.every((item) => isRecord(item) &&
        ['kpi_id', 'label', 'description', 'format'].every((field) => typeof item[field] === 'string') &&
        ['currency', 'percent', 'number', 'text'].includes(String(item.format))) ||
      !Array.isArray(value.selected) || value.selected.length > 4 ||
      !value.selected.every((item) => typeof item === 'string') ||
      new Set(value.selected).size !== value.selected.length ||
      !Array.isArray(value.resolved) || value.resolved.length !== 4 ||
      !value.resolved.every((item) => typeof item === 'string') ||
      new Set(value.resolved).size !== value.resolved.length) {
    throw new Error('The API returned unexpected KPI preferences.')
  }
  return value as KpiPreferences
}

async function request(path: string, init?: RequestInit): Promise<KpiPreferences> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    ...init,
  })
  if (!response.ok) {
    let detail: unknown
    try {
      const body: unknown = await response.json()
      detail = isRecord(body) ? body.detail : undefined
    } catch {
      // Keep the status when an upstream error has no JSON payload.
    }
    throw new ApiError(
      typeof detail === 'string' ? detail : `KPI preferences request failed (${response.status}).`,
      response.status,
    )
  }
  return parsePreferences(await response.json())
}

export function getKpiPreferences(signal?: AbortSignal): Promise<KpiPreferences> {
  return request('/api/dashboard/kpi-preferences', { signal })
}

export function saveKpiPreferences(kpiIds: string[], csrfToken: string): Promise<KpiPreferences> {
  return request('/api/dashboard/kpi-preferences', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
    body: JSON.stringify({ kpi_ids: kpiIds }),
  })
}

export function resetKpiPreferences(csrfToken: string): Promise<KpiPreferences> {
  return request('/api/dashboard/kpi-preferences', {
    method: 'DELETE',
    headers: { 'X-CSRF-Token': csrfToken },
  })
}
