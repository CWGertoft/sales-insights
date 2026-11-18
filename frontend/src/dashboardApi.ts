import { ApiError } from './auth.ts'

export type BrandOption = { brand_id: string; brand_name: string }
export type ProductOption = {
  product_id: string
  product_name: string
  brand_id: string
  brand_name: string
}
export type StoreOption = { store_id: string; store_name: string; city: string; region: string }
export type DashboardOptions = {
  brands: BrandOption[]
  products: ProductOption[]
  stores: StoreOption[]
  regions: string[]
  min_date: string | null
  max_date: string | null
}
export type DashboardFilters = {
  start_date: string
  end_date: string
  brand_id: string
  product_id: string
  store_id: string
  region: string
}
export type ComparisonStoreFilters = Pick<DashboardFilters, 'start_date' | 'end_date' | 'product_id' | 'brand_id' | 'region'>
export type KpiCard = {
  kpi_id: string
  label: string
  format: 'currency' | 'percent' | 'number' | 'text'
  value: string | number | null
  detail: string
  explanation_prompt: string | null
}
export type DashboardOverview = {
  start_date: string
  end_date: string
  previous_start_date: string
  previous_end_date: string
  trend_granularity: 'day' | 'month' | 'quarter'
  metrics: {
    revenue_sek: string
    previous_revenue_sek: string
    revenue_change_sek: string
    revenue_change_percent: string | null
    units_sold: number
    active_stores: number
    transaction_count: number
  }
  kpis: KpiCard[]
  trend: { period_start: string; revenue_sek: string }[]
  top_products: (ProductOption & { revenue_sek: string; units_sold: number })[]
  stores: (StoreOption & { revenue_sek: string; units_sold: number })[]
  comparison_product: ProductOption | null
  comparison: (StoreOption & { revenue_sek: string; units_sold: number })[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function hasStrings(value: unknown, fields: string[]): value is Record<string, string> {
  return isRecord(value) && fields.every((field) => typeof value[field] === 'string')
}

function parseOptions(value: unknown): DashboardOptions {
  if (!isRecord(value) ||
      !Array.isArray(value.brands) || !value.brands.every((item) => hasStrings(item, ['brand_id', 'brand_name'])) ||
      !Array.isArray(value.products) || !value.products.every((item) => hasStrings(item, ['product_id', 'product_name', 'brand_id', 'brand_name'])) ||
      !Array.isArray(value.stores) || !value.stores.every((item) => hasStrings(item, ['store_id', 'store_name', 'city', 'region'])) ||
      !Array.isArray(value.regions) || !value.regions.every((item) => typeof item === 'string') ||
      !(value.min_date === null || typeof value.min_date === 'string') ||
      !(value.max_date === null || typeof value.max_date === 'string')) {
    throw new Error('The API returned unexpected dashboard filters.')
  }
  return value as DashboardOptions
}

function parseOverview(value: unknown): DashboardOverview {
  if (!hasStrings(value, ['start_date', 'end_date', 'previous_start_date', 'previous_end_date', 'trend_granularity'])) {
    throw new Error('The API returned unexpected dashboard data.')
  }
  const metrics = value.metrics
  if (
      !['day', 'month', 'quarter'].includes(value.trend_granularity) ||
      !isRecord(metrics) ||
      !hasStrings(metrics, ['revenue_sek', 'previous_revenue_sek', 'revenue_change_sek']) ||
      !(metrics.revenue_change_percent === null || typeof metrics.revenue_change_percent === 'string') ||
      !['units_sold', 'active_stores', 'transaction_count'].every((field) => typeof metrics[field] === 'number') ||
      !Array.isArray(value.kpis) || value.kpis.length !== 4 ||
      !value.kpis.every((item) => hasStrings(item, ['kpi_id', 'label', 'format', 'detail']) &&
        (item.explanation_prompt == null || typeof item.explanation_prompt === 'string') &&
        ['currency', 'percent', 'number', 'text'].includes(item.format) &&
        (item.value === null || typeof item.value === 'string' || typeof item.value === 'number')) ||
      !Array.isArray(value.trend) || !value.trend.every((item) => hasStrings(item, ['period_start', 'revenue_sek'])) ||
      !Array.isArray(value.top_products) || !value.top_products.every((item) => hasStrings(item, ['product_id', 'product_name', 'brand_id', 'brand_name', 'revenue_sek']) && typeof item.units_sold === 'number') ||
      !Array.isArray(value.stores) || !value.stores.every((item) => hasStrings(item, ['store_id', 'store_name', 'city', 'region', 'revenue_sek']) && typeof item.units_sold === 'number') ||
      !(value.comparison_product === null || hasStrings(value.comparison_product, ['product_id', 'product_name', 'brand_id', 'brand_name'])) ||
      !Array.isArray(value.comparison) || !value.comparison.every((item) => hasStrings(item, ['store_id', 'store_name', 'city', 'region', 'revenue_sek']) && typeof item.units_sold === 'number')) {
    throw new Error('The API returned unexpected dashboard data.')
  }
  return value as unknown as DashboardOverview
}

async function dashboardRequest(path: string, signal?: AbortSignal): Promise<unknown> {
  const response = await fetch(path, { credentials: 'same-origin', cache: 'no-store', signal })
  if (!response.ok) {
    let detail: unknown
    try {
      const body: unknown = await response.json()
      detail = isRecord(body) ? body.detail : undefined
    } catch {
      // An HTTP status is sufficient when an upstream error has no JSON body.
    }
    throw new ApiError(
      typeof detail === 'string' ? detail : `Dashboard request failed (${response.status}).`,
      response.status,
    )
  }
  return response.json()
}

export async function getDashboardOptions(brandId: string, signal?: AbortSignal): Promise<DashboardOptions> {
  const query = brandId ? `?brand_id=${encodeURIComponent(brandId)}` : ''
  return parseOptions(await dashboardRequest(`/api/dashboard/options${query}`, signal))
}

export async function getComparisonStores(filters: ComparisonStoreFilters, signal?: AbortSignal): Promise<StoreOption[]> {
  const params = new URLSearchParams({ start_date: filters.start_date, end_date: filters.end_date, product_id: filters.product_id })
  if (filters.brand_id) params.set('brand_id', filters.brand_id)
  if (filters.region) params.set('region', filters.region)
  const value = await dashboardRequest(`/api/dashboard/comparison-stores?${params}`, signal)
  if (!Array.isArray(value) || !value.every((item) => hasStrings(item, ['store_id', 'store_name', 'city', 'region'])) ||
      new Set(value.map((item) => item.store_id)).size !== value.length) {
    throw new Error('The API returned unexpected comparison stores.')
  }
  return value as StoreOption[]
}

export async function getDashboardOverview(
  filters: DashboardFilters,
  comparisonProductId: string,
  comparisonStoreIds: string[],
  signal?: AbortSignal,
): Promise<DashboardOverview> {
  const params = new URLSearchParams({ start_date: filters.start_date, end_date: filters.end_date })
  for (const key of ['brand_id', 'product_id', 'store_id', 'region'] as const) {
    if (filters[key]) params.set(key, filters[key])
  }
  if (comparisonProductId && comparisonStoreIds.length >= 2) {
    params.set('comparison_product_id', comparisonProductId)
    for (const storeId of comparisonStoreIds) params.append('comparison_store_id', storeId)
  }
  return parseOverview(await dashboardRequest(`/api/dashboard/overview?${params}`, signal))
}

const currency = new Intl.NumberFormat('sv-SE', { style: 'currency', currency: 'SEK', maximumFractionDigits: 0 })
const number = new Intl.NumberFormat('sv-SE')
const dateFormatter = new Intl.DateTimeFormat('sv-SE', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })

export function formatMoney(value: string | number): string {
  return currency.format(Number(value))
}

export function formatNumber(value: number): string {
  return number.format(value)
}

export function formatDate(value: string): string {
  return dateFormatter.format(new Date(`${value}T00:00:00Z`))
}

export function monthEnd(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, '0')}-${String(new Date(Date.UTC(year, month, 0)).getUTCDate()).padStart(2, '0')}`
}
