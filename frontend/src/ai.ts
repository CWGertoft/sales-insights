import { ApiError } from './auth.ts'
import type { KpiContext } from './kpiExplanation.ts'

export type SalesSummary = {
  start_date: string
  end_date: string
  brands: string[]
  revenue_sek: string
  units_sold: number
}

export type VisualizationPoint = {
  key: string
  label: string
  value: string | number
  unit: 'SEK' | 'units'
  percentage: string | null
}

export type VisualizationData = {
  chart_type: 'bar' | 'line' | 'pie' | 'table'
  metric: 'revenue_sek' | 'units_sold'
  group_by: 'none' | 'product' | 'brand' | 'store' | 'day' | 'month'
  start_date: string
  end_date: string
  brands: string[]
  filters: Record<string, string>
  points: VisualizationPoint[]
  total: string | number
  truncated: boolean
}

export type SupportingMetric = {
  label: string
  value: string | number
  unit: 'SEK' | 'units' | 'percent' | 'order lines'
  context: string | null
}

export type BusinessInsight = {
  title: string
  insight_type: 'growth_opportunity' | 'performance_risk' | 'sales_trend' | 'store_performance_gap' | 'product_opportunity'
  supporting_metrics: SupportingMetric[]
  observation: string
  business_impact: string
  possible_explanation: string
  recommended_action: string
}

export type ContentBlock =
  | { type: 'text'; content: string }
  | { type: 'chart'; chart_type: 'bar' | 'line' | 'pie'; title: string; data: VisualizationData; config: { x_label: string; y_label: string; unit: 'SEK' | 'units' } }
  | { type: 'table'; title: string; columns: { key: string; label: string; format: 'text' | 'currency' | 'number' | 'percent' }[]; rows: { key: string; cells: (string | number | null)[] }[]; period: { start_date: string; end_date: string }; brands: string[]; filters: Record<string, string>; truncated: boolean }
  | { type: 'insights'; insights: BusinessInsight[] }

export type QuestionResponse = {
  status: 'answered' | 'empty' | 'unsupported'
  answer: string
  summary: SalesSummary | null
  blocks: ContentBlock[]
  context_token: string | null
  suggested_followups: string[]
  applied_scope: {
    start_date: string
    end_date: string
    date_inclusivity: 'inclusive'
    filters: Record<string, string>
    brands: string[]
    previous_start_date: string | null
    previous_end_date: string | null
  } | null
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === 'string')
}

function filters(value: unknown): value is Record<string, string> {
  return isRecord(value) && Object.values(value).every((item) => typeof item === 'string')
}

function numeric(value: unknown): value is string | number {
  return (typeof value === 'string' && value.trim() !== '' || typeof value === 'number') &&
    Number.isFinite(Number(value))
}

function parseVisualization(value: unknown): VisualizationData {
  if (!isRecord(value) ||
      !['bar', 'line', 'pie', 'table'].includes(String(value.chart_type)) ||
      !['revenue_sek', 'units_sold'].includes(String(value.metric)) ||
      !['none', 'product', 'brand', 'store', 'day', 'month'].includes(String(value.group_by)) ||
      typeof value.start_date !== 'string' || typeof value.end_date !== 'string' ||
      !strings(value.brands) || !filters(value.filters) || !Array.isArray(value.points) ||
      !numeric(value.total) || Number(value.total) < 0 || typeof value.truncated !== 'boolean') {
    throw new Error('The API returned unexpected chart data.')
  }
  const unit = value.metric === 'revenue_sek' ? 'SEK' : 'units'
  if (!value.points.every((point) => isRecord(point) &&
      typeof point.key === 'string' && typeof point.label === 'string' &&
      numeric(point.value) && Number(point.value) >= 0 && point.unit === unit &&
      (point.percentage == null || numeric(point.percentage)))) {
    throw new Error('The API returned unexpected chart data.')
  }
  if (value.chart_type === 'line' && !['day', 'month'].includes(String(value.group_by))) {
    throw new Error('The API returned unexpected chart data.')
  }
  if (value.chart_type === 'pie' && value.points.length > 8) {
    throw new Error('The API returned unexpected chart data.')
  }
  const points = value.points as Record<string, unknown>[]
  if (value.chart_type === 'pie' && (
    Math.abs(points.reduce((sum, point) => sum + Number(point.value), 0) - Number(value.total)) > 0.01 ||
    points.some((point) => !numeric(point.percentage) || Number(point.percentage) < 0 || Number(point.percentage) > 100)
  )) {
    throw new Error('The API returned unexpected chart data.')
  }
  if (value.chart_type === 'line' && points.some((point, index) =>
    !/^\d{4}-\d{2}-\d{2}$/.test(String(point.key)) ||
    (index > 0 && String(points[index - 1].key) >= String(point.key)))) {
    throw new Error('The API returned unexpected chart data.')
  }
  return value as VisualizationData
}

function parseBlock(value: unknown): ContentBlock {
  if (!isRecord(value)) throw new Error('The API returned an unexpected content block.')
  const columnCount = Array.isArray(value.columns) ? value.columns.length : 0
  if (value.type === 'text' && typeof value.content === 'string') return { type: 'text', content: value.content }
  if (value.type === 'insights' && Array.isArray(value.insights) &&
      value.insights.length > 0 && value.insights.length <= 3 &&
      value.insights.every((insight) => isRecord(insight) &&
        typeof insight.title === 'string' &&
        ['growth_opportunity', 'performance_risk', 'sales_trend', 'store_performance_gap', 'product_opportunity'].includes(String(insight.insight_type)) &&
        Array.isArray(insight.supporting_metrics) && insight.supporting_metrics.length > 0 &&
        insight.supporting_metrics.every((metric) => isRecord(metric) &&
          typeof metric.label === 'string' && numeric(metric.value) &&
          ['SEK', 'units', 'percent', 'order lines'].includes(String(metric.unit)) &&
          (metric.context === null || metric.context === undefined || typeof metric.context === 'string')) &&
        ['observation', 'business_impact', 'possible_explanation', 'recommended_action']
          .every((field) => typeof insight[field] === 'string'))) {
    return { type: 'insights', insights: value.insights as BusinessInsight[] }
  }
  if (value.type === 'chart' && typeof value.title === 'string' &&
      ['bar', 'line', 'pie'].includes(String(value.chart_type)) && isRecord(value.config) &&
      typeof value.config.x_label === 'string' && typeof value.config.y_label === 'string' &&
      ['SEK', 'units'].includes(String(value.config.unit))) {
    const data = parseVisualization(value.data)
    if (data.chart_type !== value.chart_type || value.config.unit !== (data.metric === 'revenue_sek' ? 'SEK' : 'units')) {
      throw new Error('The API returned unexpected chart data.')
    }
    return {
      type: 'chart', title: value.title,
      chart_type: value.chart_type as 'bar' | 'line' | 'pie', data,
      config: { x_label: value.config.x_label as string, y_label: value.config.y_label as string, unit: value.config.unit as 'SEK' | 'units' },
    }
  }
  if (value.type === 'table' && typeof value.title === 'string' &&
      Array.isArray(value.columns) && value.columns.length > 0 &&
      value.columns.every((column) => isRecord(column) && typeof column.key === 'string' &&
        typeof column.label === 'string' && ['text', 'currency', 'number', 'percent'].includes(String(column.format))) &&
      Array.isArray(value.rows) && value.rows.every((row) => isRecord(row) &&
        typeof row.key === 'string' && Array.isArray(row.cells) && row.cells.length === columnCount &&
        row.cells.every((cell) => cell === null || typeof cell === 'string' || typeof cell === 'number')) &&
      isRecord(value.period) && typeof value.period.start_date === 'string' &&
      typeof value.period.end_date === 'string' && strings(value.brands) && filters(value.filters) &&
      typeof value.truncated === 'boolean') {
    return {
      type: 'table', title: value.title,
      columns: value.columns as Extract<ContentBlock, { type: 'table' }>['columns'],
      rows: value.rows as Extract<ContentBlock, { type: 'table' }>['rows'],
      period: { start_date: value.period.start_date, end_date: value.period.end_date },
      brands: value.brands, filters: value.filters, truncated: value.truncated,
    }
  }
  throw new Error('The API returned an unexpected content block.')
}

export function parseQuestionResponse(value: unknown): QuestionResponse {
  if (!isRecord(value) ||
      !['answered', 'empty', 'unsupported'].includes(String(value.status)) ||
      typeof value.answer !== 'string') {
    throw new Error('The API returned an unexpected answer.')
  }
  const summary = value.summary
  if (summary !== null && summary !== undefined &&
      (!isRecord(summary) ||
       typeof summary.start_date !== 'string' ||
       typeof summary.end_date !== 'string' ||
       !strings(summary.brands) ||
       typeof summary.revenue_sek !== 'string' ||
       typeof summary.units_sold !== 'number')) {
    throw new Error('The API returned an unexpected sales summary.')
  }
  if (value.blocks !== undefined && !Array.isArray(value.blocks)) {
    throw new Error('The API returned unexpected content blocks.')
  }
  if (value.context_token != null && typeof value.context_token !== 'string') {
    throw new Error('The API returned unexpected conversation context.')
  }
  if (value.suggested_followups !== undefined && (!strings(value.suggested_followups) ||
      value.suggested_followups.length > 3 ||
      value.suggested_followups.some((item) => item.trim().length < 3 || item.length > 1000) ||
      new Set(value.suggested_followups).size !== value.suggested_followups.length)) {
    throw new Error('The API returned unexpected suggested follow-ups.')
  }
  const scope = value.applied_scope
  if (scope != null && (!isRecord(scope) || typeof scope.start_date !== 'string' ||
      typeof scope.end_date !== 'string' || scope.date_inclusivity !== 'inclusive' ||
      !filters(scope.filters) || !strings(scope.brands) ||
      !(scope.previous_start_date === null || typeof scope.previous_start_date === 'string') ||
      !(scope.previous_end_date === null || typeof scope.previous_end_date === 'string'))) {
    throw new Error('The API returned unexpected applied scope.')
  }
  return {
    status: value.status as QuestionResponse['status'],
    answer: value.answer,
    summary: summary == null ? null : summary as SalesSummary,
    blocks: value.blocks ? value.blocks.map(parseBlock) : [{ type: 'text', content: value.answer }],
    context_token: typeof value.context_token === 'string' ? value.context_token : null,
    suggested_followups: value.status === 'answered' && value.context_token && strings(value.suggested_followups)
      ? value.suggested_followups : [],
    applied_scope: scope == null ? null : scope as QuestionResponse['applied_scope'],
  }
}

export async function askQuestion(
  question: string, csrfToken: string, contextToken?: string | null, kpiContext?: KpiContext,
): Promise<QuestionResponse> {
  const response = await fetch('/api/ai/ask', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
    body: JSON.stringify({ question, ...(kpiContext ? { kpi_context: kpiContext }
      : contextToken ? { context_token: contextToken } : {}) }),
  })
  if (!response.ok) {
    let detail: unknown
    try {
      const body: unknown = await response.json()
      detail = isRecord(body) ? body.detail : undefined
    } catch {
      // Preserve the HTTP status if the response does not contain JSON.
    }
    throw new ApiError(
      typeof detail === 'string' ? detail : `Question failed (${response.status}).`,
      response.status,
    )
  }
  return parseQuestionResponse(await response.json())
}
