import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiError } from './auth'
import {
  type DashboardFilters,
  type KpiCard,
  type DashboardOptions,
  type DashboardOverview,
  type StoreOption,
  formatDate,
  formatMoney,
  formatNumber,
  getDashboardOptions,
  getDashboardOverview,
  getComparisonStores,
  monthEnd,
} from './dashboardApi'

type PeriodKind = 'month' | 'quarter' | 'year' | 'custom'
type StoreSort = 'revenue' | 'units'
type AnalyticsTab = 'performance' | 'products' | 'distribution' | 'comparison'
type ComparisonSelection = { ids: string[]; removedCount: number }

function retainComparisonStores(selected: string[], stores: StoreOption[]): ComparisonSelection {
  const allowedIds = new Set(stores.map((store) => store.store_id))
  const ids = selected.filter((id) => allowedIds.has(id))
  return { ids: ids.length === selected.length ? selected : ids, removedCount: selected.length - ids.length }
}

function kpiValue(card: KpiCard): string {
  if (card.value === null) return '—'
  if (card.format === 'currency') return formatMoney(card.value)
  if (card.format === 'number') return formatNumber(Number(card.value))
  if (card.format === 'percent') {
    const value = Number(card.value)
    return `${value > 0 ? '+' : ''}${value} %`
  }
  return String(card.value)
}

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

function periodKeys(kind: PeriodKind, minimum: string, maximum: string): string[] {
  const firstYear = Number(minimum.slice(0, 4))
  const lastYear = Number(maximum.slice(0, 4))
  const keys: string[] = []
  for (let year = lastYear; year >= firstYear; year--) {
    if (kind === 'year') keys.push(String(year))
    if (kind === 'quarter') {
      for (let quarter = 4; quarter >= 1; quarter--) {
        const start = `${year}-${String((quarter - 1) * 3 + 1).padStart(2, '0')}-01`
        if (start <= maximum && monthEnd(year, quarter * 3) >= minimum) keys.push(`${year}-Q${quarter}`)
      }
    }
    if (kind === 'month') {
      for (let month = 12; month >= 1; month--) {
        const start = `${year}-${String(month).padStart(2, '0')}-01`
        if (start <= maximum && monthEnd(year, month) >= minimum) keys.push(`${year}-${String(month).padStart(2, '0')}`)
      }
    }
  }
  return keys
}

function quarterDates(key: string): [string, string] {
  const year = Number(key.slice(0, 4))
  const quarter = Number(key.slice(-1))
  const firstMonth = (quarter - 1) * 3 + 1
  return [
    `${year}-${String(firstMonth).padStart(2, '0')}-01`,
    monthEnd(year, firstMonth + 2),
  ]
}

function latestCompleteQuarterKey(maximum: string | null): string {
  if (!maximum) return '2026-Q2'
  let year = Number(maximum.slice(0, 4))
  let quarter = Math.ceil(Number(maximum.slice(5, 7)) / 3)
  if (maximum < quarterDates(`${year}-Q${quarter}`)[1]) {
    quarter -= 1
    if (quarter === 0) {
      year -= 1
      quarter = 4
    }
  }
  return `${year}-Q${quarter}`
}

function periodDates(kind: PeriodKind, key: string, customStart: string, customEnd: string, options: DashboardOptions): [string, string] {
  if (kind === 'custom') return [customStart, customEnd]
  const year = Number(key.slice(0, 4))
  let start: string
  let end: string
  if (kind === 'month') {
    const month = Number(key.slice(5, 7))
    start = `${key}-01`
    end = monthEnd(year, month)
  } else if (kind === 'quarter') {
    [start, end] = quarterDates(key)
  } else {
    start = `${year}-01-01`
    end = `${year}-12-31`
  }
  return [
    options.min_date && start < options.min_date ? options.min_date : start,
    options.max_date && end > options.max_date ? options.max_date : end,
  ]
}

function TrendChart({ overview }: { overview: DashboardOverview }) {
  const points = overview.trend
  const maximum = Math.max(...points.map((point) => Number(point.revenue_sek)), 0)
  if (maximum === 0) return <p className="empty">No recorded sales in this period. Try another filter or date range.</p>
  const width = 940
  const height = 260
  const left = 76
  const right = 20
  const top = 20
  const bottom = 48
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const coordinates = points.map((point, index) => ({
    x: left + (points.length === 1 ? plotWidth / 2 : index * plotWidth / (points.length - 1)),
    y: top + plotHeight * (1 - Number(point.revenue_sek) / maximum),
    point,
  }))
  const line = coordinates.map(({ x, y }) => `${x},${y}`).join(' ')
  const labelStep = Math.max(1, Math.ceil(points.length / 6))
  return (
    <div className="trend-wrap">
      <svg className="trend-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Revenue trend from ${formatDate(overview.start_date)} to ${formatDate(overview.end_date)}. Total ${formatMoney(overview.metrics.revenue_sek)}.`}>
        {[0, 0.5, 1].map((fraction) => {
          const y = top + plotHeight * (1 - fraction)
          return <g key={fraction}>
            <line x1={left} y1={y} x2={width - right} y2={y} className="chart-grid" />
            <text x={left - 12} y={y + 4} textAnchor="end" className="chart-label">{formatMoney(maximum * fraction)}</text>
          </g>
        })}
        <polyline points={line} fill="none" className="chart-line" />
        {coordinates.map(({ x, y, point }, index) => <g key={point.period_start}>
          <circle cx={x} cy={y} r="5" className="chart-point">
            <title>{formatDate(point.period_start)}: {formatMoney(point.revenue_sek)}</title>
          </circle>
          {(index % labelStep === 0 || index === points.length - 1) && <text x={x} y={height - 14} textAnchor="middle" className="chart-label">{formatDate(point.period_start)}</text>}
        </g>)}
      </svg>
      <div className="sr-only">
        {points.map((point) => <span key={point.period_start}>{formatDate(point.period_start)}: {formatMoney(point.revenue_sek)}. </span>)}
      </div>
    </div>
  )
}

function TopProducts({ overview }: { overview: DashboardOverview }) {
  const top = overview.top_products
  const maximum = Math.max(...top.map((product) => Number(product.revenue_sek)), 0)
  return <div className="analytics-content">
    <div className="section-heading"><div><h2 id="products-heading">Top five products</h2><p>Ranked by revenue in your selected scope</p></div></div>
    {top.length === 0 ? <p className="empty">No products sold for these filters.</p> : <ol className="product-list">
      {top.map((product, index) => <li key={product.product_id}>
        <span className="rank">{String(index + 1).padStart(2, '0')}</span>
        <div className="product-detail"><div className="product-line"><strong>{product.product_name}</strong><span>{formatMoney(product.revenue_sek)}</span></div>
          <div className="product-meta"><span>{product.brand_name} · {formatNumber(product.units_sold)} units</span></div>
          <div className="bar-track" role="img" aria-label={`${product.product_name}: ${formatMoney(product.revenue_sek)}, ${formatNumber(product.units_sold)} units`}><div className="bar-fill" style={{ width: `${maximum ? Number(product.revenue_sek) / maximum * 100 : 0}%` }} /></div>
        </div>
      </li>)}
    </ol>}
  </div>
}

function StorePerformance({ overview, sort, onSort }: { overview: DashboardOverview; sort: StoreSort; onSort: (sort: StoreSort) => void }) {
  const stores = [...overview.stores].sort((a, b) =>
    sort === 'revenue'
      ? Number(b.revenue_sek) - Number(a.revenue_sek) || a.store_name.localeCompare(b.store_name)
      : b.units_sold - a.units_sold || a.store_name.localeCompare(b.store_name),
  )
  return <div className="analytics-content">
      <div className="section-heading"><div><h2 id="stores-heading">Store performance</h2><p>{stores.length} stores with sales in your selected scope</p></div></div>
      {stores.length === 0 ? <p className="empty">No stores recorded sales for these filters.</p> : <div className="table-scroll"><table>
        <thead><tr><th scope="col">Store</th><th scope="col">City / region</th><th scope="col" aria-sort={sort === 'revenue' ? 'descending' : 'none'}><button type="button" className="sort-button" onClick={() => onSort('revenue')}>Revenue {sort === 'revenue' ? '↓' : ''}</button></th><th scope="col" aria-sort={sort === 'units' ? 'descending' : 'none'}><button type="button" className="sort-button" onClick={() => onSort('units')}>Units {sort === 'units' ? '↓' : ''}</button></th></tr></thead>
        <tbody>{stores.map((store) => <tr key={store.store_id}><th scope="row">{store.store_name}</th><td>{store.city}<span className="cell-secondary">{store.region}</span></td><td className="numeric">{formatMoney(store.revenue_sek)}</td><td className="numeric">{formatNumber(store.units_sold)}</td></tr>)}</tbody>
      </table></div>}
  </div>
}

export function Comparison({ options, overview, productId, storeIds, onProductChange, onStoreToggle,
  onlyWithSales, onOnlyWithSalesChange, loadingStores, storeError, removedStoreCount, onRetryStores, validRange,
  loadingResults, resultsError }: {
  options: DashboardOptions
  overview: DashboardOverview | null
  productId: string
  storeIds: string[]
  onProductChange: (id: string) => void
  onStoreToggle: (id: string) => void
  onlyWithSales: boolean
  onOnlyWithSalesChange: (value: boolean) => void
  loadingStores: boolean
  storeError: string | null
  removedStoreCount: number
  onRetryStores: () => void
  validRange: boolean
  loadingResults: boolean
  resultsError: string | null
}) {
  const ready = Boolean(productId && validRange && !loadingStores && !storeError)
  const results = ready && storeIds.length >= 2 && overview?.comparison_product?.product_id === productId &&
    overview.comparison.length === storeIds.length && overview.comparison.every((store) => storeIds.includes(store.store_id))
    ? overview.comparison : []
  const maxRevenue = Math.max(...results.map((entry) => Number(entry.revenue_sek)), 0)
  const maxUnits = Math.max(...results.map((entry) => entry.units_sold), 0)
  return <section className="analytics-content comparison" aria-labelledby="comparison-heading">
    <div className="section-heading"><div><h2 id="comparison-heading">Product across stores</h2><p>Compare recorded revenue and units in the same period</p></div></div>
    <p className="section-description">Choose one product and at least two stores. These selections define the comparison independently of the main store filter. Bars show recorded sales; zero does not imply demand or stock availability.</p>
    <div className="comparison-controls">
      <div className="field"><label htmlFor="comparison-product">Product</label><select id="comparison-product" value={productId} onChange={(event) => onProductChange(event.target.value)}><option value="">Select a product</option>{options.products.map((product) => <option key={product.product_id} value={product.product_id}>{product.product_name} · {product.brand_name}</option>)}</select></div>
      <fieldset className="store-picker"><legend>Stores to compare <span>({storeIds.length} selected)</span></legend>
        <label className="comparison-sales-filter"><input type="checkbox" checked={onlyWithSales} disabled={!productId} onChange={(event) => onOnlyWithSalesChange(event.target.checked)} />Only stores with sales</label>
        <div className="comparison-store-list">
          {loadingStores && <p className="hint store-picker-feedback" role="status">Loading stores with sales…</p>}
          {storeError && <p className="field-error store-picker-feedback" role="alert">{storeError} <button type="button" className="text-button" onClick={onRetryStores}>Retry stores</button></p>}
          <div className="store-checks" aria-busy={loadingStores}>{options.stores.map((store) => <label key={store.store_id} className="check-row"><input type="checkbox" disabled={!ready} checked={storeIds.includes(store.store_id)} onChange={() => onStoreToggle(store.store_id)} /><span>{store.store_name}<small>{store.city}</small></span></label>)}</div>
        </div>
        {ready && options.stores.length === 0 && <p className="hint">{onlyWithSales ? 'No stores recorded sales of this product during the selected period. Turn off “Only stores with sales” to include zero-sales stores.' : 'No stores match the selected region.'}</p>}
        {ready && onlyWithSales && options.stores.length === 1 && <p className="hint">Only one store recorded sales of this product during the selected period. Choose another period or turn off “Only stores with sales”.</p>}
      </fieldset>
    </div>
    {ready && removedStoreCount > 0 && <p className="hint" role="status">Removed {removedStoreCount} selected {removedStoreCount === 1 ? 'store that no longer matches' : 'stores that no longer match'} the comparison filters.</p>}
    {ready && options.stores.length >= 2 && storeIds.length < 2 && <p className="hint">Select at least two stores to see the comparison.</p>}
    {!productId && <p className="hint">Select a product to begin comparing stores.</p>}
    {loadingResults && <p className="hint" role="status">Loading comparison…</p>}
    {resultsError && <p className="field-error" role="alert">{resultsError}</p>}
    {results.length > 0 && <div className="comparison-results"><div className="legend"><span><i className="legend-swatch revenue-swatch" /> Revenue</span><span><i className="legend-swatch units-swatch" /> Units</span></div>{results.map((entry) => <div className="comparison-row" key={entry.store_id}><strong>{entry.store_name}</strong><span className="cell-secondary">{entry.city}</span><div className="comparison-bars"><div className="comparison-bar-line"><div className="bar-track"><div className="bar-fill" style={{ width: `${maxRevenue ? Number(entry.revenue_sek) / maxRevenue * 100 : 0}%` }} /></div><span>{formatMoney(entry.revenue_sek)}</span></div><div className="comparison-bar-line"><div className="bar-track"><div className="bar-fill bar-fill--units" style={{ width: `${maxUnits ? entry.units_sold / maxUnits * 100 : 0}%` }} /></div><span>{formatNumber(entry.units_sold)} units</span></div></div></div>)}</div>}
  </section>
}

export function Dashboard({ onSessionExpired, subdued, refreshKey, onExplainKpi, asking }: {
  onSessionExpired: () => void
  subdued: boolean
  refreshKey: number
  onExplainKpi: (card: KpiCard, filters: DashboardFilters, displayScope: string) => void
  asking: boolean
}) {
  const [brandId, setBrandId] = useState('')
  const [productId, setProductId] = useState('')
  const [storeId, setStoreId] = useState('')
  const [region, setRegion] = useState('')
  const [periodKind, setPeriodKind] = useState<PeriodKind>('quarter')
  const [periodKey, setPeriodKey] = useState('')
  const [customStart, setCustomStart] = useState('2026-04-01')
  const [customEnd, setCustomEnd] = useState('2026-06-30')
  const [comparisonProductId, setComparisonProductId] = useState('')
  const [comparisonSelection, setComparisonSelection] = useState<ComparisonSelection>({ ids: [], removedCount: 0 })
  const [onlyStoresWithSales, setOnlyStoresWithSales] = useState(true)
  const [comparisonAvailability, setComparisonAvailability] = useState<{ key: string; stores: StoreOption[]; error: string | null } | null>(null)
  const [comparisonRefreshKey, setComparisonRefreshKey] = useState(0)
  const [comparisonResult, setComparisonResult] = useState<{ key: string; overview: DashboardOverview | null; error: string | null } | null>(null)
  const [options, setOptions] = useState<DashboardOptions | null>(null)
  const [overview, setOverview] = useState<DashboardOverview | null>(null)
  const [overviewRefreshKey, setOverviewRefreshKey] = useState(0)
  const [loadingOptions, setLoadingOptions] = useState(true)
  const [loadingOverview, setLoadingOverview] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sort, setSort] = useState<StoreSort>('revenue')
  const [activeTab, setActiveTab] = useState<AnalyticsTab>('performance')
  const [filtersOpen, setFiltersOpen] = useState(false)
  const filterDialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = filterDialog.current
    if (!dialog) return
    if (filtersOpen && !dialog.open) {
      dialog.showModal()
      dialog.querySelector('button')?.focus()
    }
    if (!filtersOpen && dialog.open) dialog.close()
  }, [filtersOpen])

  useEffect(() => {
    const controller = new AbortController()
    setLoadingOptions(true)
    getDashboardOptions(brandId, controller.signal)
      .then((result) => {
        if (!brandId && result.brands.length === 1) {
          setBrandId(result.brands[0].brand_id)
        } else {
          setOptions(result)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (isAbort(requestError)) return
        if (requestError instanceof ApiError && requestError.status === 401) onSessionExpired()
        else setError('Could not load dashboard filters. Please refresh and try again.')
      })
      .finally(() => { if (!controller.signal.aborted) setLoadingOptions(false) })
    return () => controller.abort()
  }, [brandId, onSessionExpired])

  const keys = useMemo(() => options?.min_date && options.max_date ? periodKeys(periodKind, options.min_date, options.max_date) : [], [options, periodKind])
  const defaultQuarterKey = latestCompleteQuarterKey(options?.max_date ?? null)
  const activeKey = keys.includes(periodKey)
    ? periodKey
    : periodKind === 'quarter' && keys.includes(defaultQuarterKey)
      ? defaultQuarterKey
      : keys[0] ?? periodKey
  const [startDate, endDate] = options ? periodDates(periodKind, activeKey, customStart, customEnd, options) : ['2026-04-01', '2026-06-30']
  const validRange = Boolean(startDate && endDate && startDate <= endDate && (!options?.min_date || startDate >= options.min_date) && (!options?.max_date || endDate <= options.max_date))
  const filters: DashboardFilters = useMemo(() => ({ start_date: startDate, end_date: endDate, brand_id: brandId, product_id: productId, store_id: storeId, region }), [startDate, endDate, brandId, productId, storeId, region])
  const comparisonFilters = useMemo(() => ({ start_date: startDate, end_date: endDate, brand_id: brandId, product_id: comparisonProductId, region }), [startDate, endDate, brandId, comparisonProductId, region])
  const comparisonKey = JSON.stringify([comparisonFilters, comparisonRefreshKey])
  const currentAvailability = comparisonAvailability?.key === comparisonKey ? comparisonAvailability : null
  const loadingComparisonStores = Boolean(onlyStoresWithSales && comparisonProductId && validRange && !currentAvailability)
  const comparisonStoreError = onlyStoresWithSales ? currentAvailability?.error ?? null : null
  const comparisonStores = useMemo(() => {
    if (!comparisonProductId || !validRange) return []
    return onlyStoresWithSales ? currentAvailability?.stores ?? [] : options?.stores.filter((store) => !region || store.region === region) ?? []
  }, [comparisonProductId, validRange, onlyStoresWithSales, currentAvailability, options, region])
  const comparisonStoreIds = useMemo(() => retainComparisonStores(comparisonSelection.ids, comparisonStores).ids, [comparisonSelection.ids, comparisonStores])
  const comparisonResultKey = JSON.stringify([comparisonFilters, comparisonStoreIds])
  const currentComparisonResult = comparisonResult?.key === comparisonResultKey ? comparisonResult : null
  const hasComparison = Boolean(comparisonProductId && validRange && comparisonStoreIds.length >= 2)

  useEffect(() => {
    if (!onlyStoresWithSales || !options || !validRange || !comparisonProductId || currentAvailability) return
    const controller = new AbortController()
    getComparisonStores(comparisonFilters, controller.signal)
      .then((stores) => {
        if (controller.signal.aborted) return
        setComparisonAvailability({ key: comparisonKey, stores, error: null })
        setComparisonSelection((current) => retainComparisonStores(current.ids, stores))
      })
      .catch((requestError: unknown) => {
        if (controller.signal.aborted || isAbort(requestError)) return
        if (requestError instanceof ApiError && requestError.status === 401) onSessionExpired()
        else setComparisonAvailability({ key: comparisonKey, stores: [], error: 'Could not load stores with sales. Retry or turn the filter off.' })
      })
    return () => controller.abort()
  }, [onlyStoresWithSales, options, validRange, comparisonProductId, comparisonFilters, comparisonKey, currentAvailability, onSessionExpired])

  useEffect(() => {
    if (!options || !hasComparison) return
    const controller = new AbortController()
    // Comparison changes never replace the dashboard's KPI/trend data.
    getDashboardOverview({ ...comparisonFilters, store_id: '' }, comparisonProductId, comparisonStoreIds, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setComparisonResult({ key: comparisonResultKey, overview: result, error: null })
      })
      .catch((requestError: unknown) => {
        if (controller.signal.aborted || isAbort(requestError)) return
        if (requestError instanceof ApiError && requestError.status === 401) onSessionExpired()
        else setComparisonResult({ key: comparisonResultKey, overview: null, error: 'Comparison data is unavailable. Try selecting the stores again.' })
      })
    return () => controller.abort()
  }, [options, hasComparison, comparisonFilters, comparisonProductId, comparisonStoreIds, comparisonResultKey, onSessionExpired])

  useEffect(() => {
    if (!options || !validRange) { setOverview(null); return }
    const controller = new AbortController()
    setLoadingOverview(true)
    setOverview(null)
    getDashboardOverview(filters, '', [], controller.signal)
      .then((result) => { if (!controller.signal.aborted) { setOverview(result); setError(null) } })
      .catch((requestError: unknown) => {
        if (isAbort(requestError)) return
        if (requestError instanceof ApiError && requestError.status === 401) onSessionExpired()
        else if (requestError instanceof ApiError && (requestError.status === 404 || requestError.status === 422)) setError('A selected filter is no longer valid. Reset filters or choose another option.')
        else setError('Dashboard data is unavailable. Please try again.')
      })
      .finally(() => { if (!controller.signal.aborted) setLoadingOverview(false) })
    return () => controller.abort()
  }, [options, validRange, filters, overviewRefreshKey, refreshKey, onSessionExpired])

  function changeBrand(value: string) {
    setBrandId(value)
    if (value !== brandId) setOptions(null)
    setOverview(null)
    setProductId('')
    setStoreId('')
    setRegion('')
    setComparisonProductId('')
    setComparisonSelection({ ids: [], removedCount: 0 })
  }

  function changeRegion(value: string) {
    setRegion(value)
    if (storeId && options?.stores.find((store) => store.store_id === storeId)?.region !== value && value) setStoreId('')
    if (!onlyStoresWithSales) setComparisonSelection((current) => retainComparisonStores(current.ids, options?.stores.filter((store) => !value || store.region === value) ?? []))
  }

  function changeStore(value: string) {
    setStoreId(value)
  }

  function resetFilters() {
    changeBrand(options?.brands.length === 1 ? options.brands[0].brand_id : '')
    setPeriodKind('quarter')
    setPeriodKey(defaultQuarterKey)
    const [resetStart, resetEnd] = quarterDates(defaultQuarterKey)
    setCustomStart(resetStart)
    setCustomEnd(resetEnd)
    setOverviewRefreshKey((current) => current + 1)
  }

  const filteredStores = options?.stores.filter((store) => !region || store.region === region) ?? []
  const scope = brandId ? options?.brands.find((brand) => brand.brand_id === brandId)?.brand_name ?? 'Selected brand' : 'All your brands'
  const scopeDetails = [
    scope,
    productId && options?.products.find((product) => product.product_id === productId)?.product_name,
    storeId && options?.stores.find((store) => store.store_id === storeId)?.store_name,
    region,
  ].filter(Boolean).join(' · ')
  const changeAmount = Number(overview?.metrics.revenue_change_sek ?? 0)
  const periodLabel = periodKind === 'quarter'
    ? `${activeKey.slice(-2)} ${activeKey.slice(0, 4)}`
    : periodKind === 'year' ? `${activeKey} through ${formatDate(endDate)}`
      : `${formatDate(startDate)} – ${formatDate(endDate)}`
  const tabs: { id: AnalyticsTab; title: string; subtitle: string }[] = [
    { id: 'performance', title: 'Performance', subtitle: 'Sales over time' },
    { id: 'products', title: 'Product mix', subtitle: 'Top-selling products' },
    { id: 'distribution', title: 'Distribution', subtitle: 'Store performance' },
    { id: 'comparison', title: 'Side by side', subtitle: 'Compare across stores' },
  ]

  return <div className={`dashboard ${subdued ? 'dashboard--subdued' : ''}`}>
    <div className="filter-toolbar"><button className="filter-button" type="button" onClick={() => setFiltersOpen(true)} aria-haspopup="dialog"><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M3 5h18l-7 8v6l-4 2v-8L3 5Z" /></svg>Filter</button><span>{scopeDetails} · {formatDate(startDate)} – {formatDate(endDate)}</span></div>
    <dialog ref={filterDialog} className="filter-drawer" aria-labelledby="filter-title" onClose={() => setFiltersOpen(false)}>
      <div className="drawer-heading"><div><h2 id="filter-title">Filters</h2><p>Explore your authorized sales data</p></div><button className="drawer-close" type="button" onClick={() => setFiltersOpen(false)} aria-label="Close filters"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M5 5 19 19M19 5 5 19" /></svg></button></div>
      {loadingOptions && <p role="status" className="loading-inline">Loading available filters…</p>}
      {options && <div className="filter-grid">
        <div className="field"><label htmlFor="period-kind">Period</label><select id="period-kind" value={periodKind} onChange={(event) => { const value = event.target.value as PeriodKind; setPeriodKind(value); setPeriodKey(value === 'month' ? '2026-06' : value === 'quarter' ? '2026-Q2' : '2026') }}><option value="month">Month</option><option value="quarter">Quarter</option><option value="year">Year</option><option value="custom">Custom dates</option></select></div>
        {periodKind === 'custom' ? <><div className="field"><label htmlFor="custom-start">From</label><input id="custom-start" type="date" min={options.min_date ?? undefined} max={options.max_date ?? undefined} value={customStart} onChange={(event) => setCustomStart(event.target.value)} /></div><div className="field"><label htmlFor="custom-end">To</label><input id="custom-end" type="date" min={options.min_date ?? undefined} max={options.max_date ?? undefined} value={customEnd} onChange={(event) => setCustomEnd(event.target.value)} /></div></> : <div className="field"><label htmlFor="period-key">{periodKind === 'month' ? 'Month' : periodKind === 'quarter' ? 'Quarter' : 'Year'}</label><select id="period-key" value={activeKey} onChange={(event) => setPeriodKey(event.target.value)}>{keys.map((key) => <option key={key} value={key}>{key.replace('-Q', ' · Q')}</option>)}</select></div>}
        <div className="field"><label htmlFor="brand">Brand</label><select id="brand" value={brandId} onChange={(event) => changeBrand(event.target.value)} disabled={options.brands.length === 1}>{options.brands.length > 1 && <option value="">All your brands</option>}{options.brands.map((brand) => <option key={brand.brand_id} value={brand.brand_id}>{brand.brand_name}</option>)}</select></div>
        <div className="field"><label htmlFor="product">Product</label><select id="product" value={productId} onChange={(event) => { setProductId(event.target.value); setComparisonProductId(event.target.value) }}><option value="">All products</option>{options.products.map((product) => <option key={product.product_id} value={product.product_id}>{product.product_name} · {product.brand_name}</option>)}</select></div>
        <div className="field"><label htmlFor="region">Region</label><select id="region" value={region} onChange={(event) => changeRegion(event.target.value)}><option value="">All regions</option>{options.regions.map((value) => <option key={value} value={value}>{value}</option>)}</select></div>
        <div className="field"><label htmlFor="store">Store</label><select id="store" value={storeId} onChange={(event) => changeStore(event.target.value)}><option value="">All stores</option>{filteredStores.map((store) => <option key={store.store_id} value={store.store_id}>{store.store_name}</option>)}</select></div>
      </div>}
      {!validRange && <p role="alert" className="field-error">Choose a date range within the available data, with From before To.</p>}
      <div className="drawer-actions"><button className="text-button" type="button" title="Reset filters to the latest complete quarter" onClick={resetFilters}>Reset filters</button><button className="primary-button" type="button" onClick={() => setFiltersOpen(false)}>View dashboard</button></div>
    </dialog>
    {error && <div className="error-banner" role="alert">{error}</div>}
    <section aria-label="Key performance indicators" className="kpi-grid">
      {loadingOverview || !overview ? ['Total revenue', 'Revenue change', 'Units sold', 'Active stores'].map((label) => <article className="kpi surface kpi--loading" key={label}><span>{label}</span><div className="skeleton" /><div className="skeleton skeleton--short" /></article>) : <>
        {overview.kpis.map((card) => <article className={`kpi surface ${card.format === 'text' ? 'kpi--text' : ''}`} key={card.kpi_id}>
          <span>{card.label}</span>
          <strong title={card.format === 'text' ? kpiValue(card) : undefined}>{kpiValue(card)}</strong>
          {card.kpi_id === 'total_revenue'
            ? <small>{periodLabel} · {scopeDetails}</small>
            : card.kpi_id === 'revenue_growth'
              ? <><small>{changeAmount > 0 ? '+' : ''}{formatMoney(overview.metrics.revenue_change_sek)} vs {formatDate(overview.previous_start_date)} – {formatDate(overview.previous_end_date)}</small>{card.value === null && <small>Percentage unavailable: no prior revenue</small>}</>
              : card.kpi_id === 'top_product' && overview.top_products[0]
                ? <small>{formatMoney(overview.top_products[0].revenue_sek)} · {formatNumber(overview.top_products[0].units_sold)} units</small>
                : card.kpi_id === 'top_store' && overview.stores[0]
                  ? <small>{formatMoney(overview.stores[0].revenue_sek)} · {formatNumber(overview.stores[0].units_sold)} units</small>
                  : <small>{card.detail}</small>}
          {card.explanation_prompt
            ? <button type="button" className="kpi-explain" disabled={asking}
                aria-label={`Explain ${card.label} with AI`}
                onClick={() => onExplainKpi(card, filters, `${scopeDetails} · ${overview.start_date} – ${overview.end_date} (inclusive)${card.kpi_id === 'revenue_growth' ? ` · Preceding equal-length period: ${overview.previous_start_date} – ${overview.previous_end_date}` : ''}`)}>
                Explain <svg width="14" height="14" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m10 2 2.2 5.8L18 10l-5.8 2.2L10 18l-2.2-5.8L2 10l5.8-2.2L10 2Z" fill="currentColor" /></svg>
              </button>
            : <small>AI explanation is unavailable for this metric.</small>}
        </article>)}
      </>}
    </section>
    <section className="analytics-shell surface" aria-label="Sales analytics">
      <div className="analytics-tabs" role="tablist" aria-label="Analytics views">{tabs.map((tab, index) => <button id={`analytics-tab-${tab.id}`} key={tab.id} type="button" role="tab" aria-selected={activeTab === tab.id} aria-controls="analytics-panel" tabIndex={activeTab === tab.id ? 0 : -1} className={activeTab === tab.id ? 'analytics-tab analytics-tab--active' : 'analytics-tab'} onClick={() => setActiveTab(tab.id)} onKeyDown={(event) => {
        if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return
        event.preventDefault()
        const next = tabs[(index + (event.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length].id
        setActiveTab(next)
        document.getElementById(`analytics-tab-${next}`)?.focus()
      }}><strong>{tab.title}</strong><span>{tab.subtitle}</span></button>)}</div>
      <div id="analytics-panel" role="tabpanel" aria-labelledby={`analytics-tab-${activeTab}`} tabIndex={0}>
        {activeTab === 'comparison' && options ? <Comparison
            options={{ ...options, stores: comparisonStores }}
            overview={hasComparison ? currentComparisonResult?.overview ?? null : null}
            productId={comparisonProductId}
            storeIds={comparisonStoreIds}
            onProductChange={(id) => { setComparisonProductId(id); if (productId) setProductId(id) }}
            onStoreToggle={(id) => {
              setComparisonSelection({ ids: comparisonStoreIds.includes(id) ? comparisonStoreIds.filter((value) => value !== id) : [...comparisonStoreIds, id], removedCount: 0 })
            }}
            onlyWithSales={onlyStoresWithSales}
            onOnlyWithSalesChange={(value) => {
              setOnlyStoresWithSales(value)
              setComparisonSelection((current) => value && currentAvailability && !currentAvailability.error
                ? retainComparisonStores(current.ids, currentAvailability.stores)
                : { ...current, removedCount: 0 })
            }}
            loadingStores={loadingComparisonStores}
            storeError={comparisonStoreError}
            removedStoreCount={comparisonSelection.removedCount}
            onRetryStores={() => setComparisonRefreshKey((current) => current + 1)}
            validRange={validRange}
            loadingResults={hasComparison && !currentComparisonResult}
            resultsError={hasComparison ? currentComparisonResult?.error ?? null : null}
          /> : !overview ? <p className="loading-block" role="status">{loadingOverview ? 'Loading analytics…' : 'Choose valid filters to see sales.'}</p> : <>
          {activeTab === 'performance' && <div className="analytics-content"><div className="section-heading"><div><h2 id="trend-heading">Sales over time</h2><p>Revenue · SEK · {overview.trend_granularity}</p></div></div><TrendChart overview={overview} /></div>}
          {activeTab === 'products' && <TopProducts overview={overview} />}
          {activeTab === 'distribution' && <StorePerformance overview={overview} sort={sort} onSort={setSort} />}
        </>}
      </div>
    </section>
  </div>
}
