import type { QuestionResponse, SupportingMetric } from './ai'
import { formatDate } from './dashboardApi'

type DisplayValue = { source: string; display: string; metric: boolean }
const number = new Intl.NumberFormat('sv-SE', { maximumFractionDigits: 20 })
const currency = new Intl.NumberFormat('sv-SE', {
  style: 'currency', currency: 'SEK', minimumFractionDigits: 0, maximumFractionDigits: 20,
})
const dateRange = new Intl.DateTimeFormat('sv-SE', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
})

export function overviewValues(response: QuestionResponse): DisplayValue[] {
  const values: DisplayValue[] = []
  function period(start: string, end: string) {
    values.push(
      { source: `${start} to ${end}`, display: dateRange.formatRange(new Date(`${start}T00:00:00Z`), new Date(`${end}T00:00:00Z`)), metric: false },
      { source: start, display: formatDate(start), metric: false },
      { source: end, display: formatDate(end), metric: false },
    )
  }
  function metric(value: string | number, unit: SupportingMetric['unit']) {
    if (!Number.isFinite(Number(value))) return
    if (unit === 'SEK') values.push({ source: `SEK ${value}`, display: currency.format(Number(value)), metric: true })
    else if (unit === 'percent') {
      for (const separator of ['', ' ']) values.push({ source: `${value}${separator}%`, display: `${number.format(Number(value))} %`, metric: true })
    } else values.push({ source: `${value} ${unit}`, display: `${number.format(Number(value))} ${unit}`, metric: true })
  }
  if (response.applied_scope) {
    const scope = response.applied_scope
    period(scope.start_date, scope.end_date)
    if (scope.previous_start_date && scope.previous_end_date) period(scope.previous_start_date, scope.previous_end_date)
  }
  if (response.summary) {
    period(response.summary.start_date, response.summary.end_date)
    metric(response.summary.revenue_sek, 'SEK')
    metric(response.summary.units_sold, 'units')
  }
  for (const block of response.blocks) {
    if (block.type === 'insights') {
      for (const insight of block.insights) {
        for (const item of insight.supporting_metrics) metric(item.value, item.unit)
      }
    } else if (block.type === 'table') {
      period(block.period.start_date, block.period.end_date)
      for (const row of block.rows) {
        block.columns.forEach((column, index) => {
          const value = row.cells[index]
          if (value === null || column.format === 'text') return
          if (column.format === 'currency') metric(value, 'SEK')
          else if (column.format === 'percent') metric(value, 'percent')
          else if (column.key === 'units' || column.key === 'units_sold') metric(value, 'units')
        })
      }
    } else if (block.type === 'chart') {
      period(block.data.start_date, block.data.end_date)
      metric(block.data.total, block.config.unit)
      for (const point of block.data.points) {
        metric(point.value, point.unit)
        if (point.percentage !== null) metric(point.percentage, 'percent')
      }
    }
  }
  return [...new Map(values.map((value) => [value.source, value])).values()]
    .sort((left, right) => right.source.length - left.source.length)
}

function isWordCharacter(character: string | undefined): boolean {
  return character !== undefined && (
    '0123456789_'.includes(character) || character.toLowerCase() !== character.toUpperCase()
  )
}

export function overviewTextParts(text: string, values: DisplayValue[]): { text: string; metric: boolean }[] {
  const parts: { text: string; metric: boolean }[] = []
  let plainStart = 0
  let cursor = 0
  // Match only literal values supplied by structured data, never infer metrics from prose.
  while (cursor < text.length && values.length > 0) {
    const match = values.find((value) => {
      if (!text.startsWith(value.source, cursor)) return false
      const end = cursor + value.source.length
      const continuesDecimal = (text[end] === '.' || text[end] === ',') &&
        text[end + 1] !== undefined && '0123456789'.includes(text[end + 1])
      return !isWordCharacter(text[cursor - 1]) && !isWordCharacter(text[end]) &&
        !continuesDecimal
    })
    if (!match) { cursor += 1; continue }
    if (plainStart < cursor) parts.push({ text: text.slice(plainStart, cursor), metric: false })
    parts.push({ text: match.display, metric: match.metric })
    cursor += match.source.length
    plainStart = cursor
  }
  if (plainStart < text.length) parts.push({ text: text.slice(plainStart), metric: false })
  return parts
}
