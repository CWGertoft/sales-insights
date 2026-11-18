import type { DashboardFilters, KpiCard } from './dashboardApi.ts'

export type KpiContext = {
  kpi_id: string
  session_binding: string
  start_date: string
  end_date: string
  date_inclusivity: 'inclusive'
  comparison: 'preceding_equal_length' | null
  brand_id?: string
  product_id?: string
  store_id?: string
  region?: string
}

export type KpiPrefill = {
  question: string
  context: KpiContext
  displayScope: string
}

export function createKpiPrefill(
  card: KpiCard, filters: DashboardFilters, sessionBinding: string, displayScope: string,
): KpiPrefill | null {
  if (!card.explanation_prompt) return null
  return {
    question: card.explanation_prompt,
    displayScope,
    context: {
      kpi_id: card.kpi_id,
      session_binding: sessionBinding,
      start_date: filters.start_date,
      end_date: filters.end_date,
      date_inclusivity: 'inclusive',
      comparison: card.kpi_id === 'revenue_growth' ? 'preceding_equal_length' : null,
      ...Object.fromEntries(['brand_id', 'product_id', 'store_id', 'region']
        .filter((field) => filters[field as keyof DashboardFilters])
        .map((field) => [field, filters[field as keyof DashboardFilters]])),
    },
  }
}
