import { memo } from 'react'
import { type ContentBlock, type VisualizationData } from './ai'
import { formatDate, formatMoney, formatNumber } from './dashboardApi'

type ChartBlock = Extract<ContentBlock, { type: 'chart' }>
type TableBlock = Extract<ContentBlock, { type: 'table' }>

const pieColors = ['#111111', '#f54e00', '#7967b4', '#b58a51', '#6f8b79', '#c48b94', '#68829d', '#a7a19a']

function formatted(value: string | number, unit: 'SEK' | 'units'): string {
  return unit === 'SEK' ? formatMoney(value) : `${formatNumber(Number(value))} units`
}

function AnalysisScope({ startDate, endDate, brands, filters }: {
  startDate: string; endDate: string; brands: string[]; filters: Record<string, string>
}) {
  return <p className="chat-visual-scope">
    {formatDate(startDate)} – {formatDate(endDate)} · {brands.join(', ') || 'No assigned brands'}
    {Object.entries(filters).map(([key, value]) => <span key={key}> · {key.replaceAll('_', ' ')}: {value}</span>)}
  </p>
}

function BarChart({ data }: { data: VisualizationData }) {
  const max = Math.max(0, ...data.points.map((point) => Number(point.value)))
  if (!max) return <p className="chat-visual-empty">No recorded sales for this chart.</p>
  return <ol className="chat-bars">
    {data.points.map((point) => <li key={point.key}>
      <span className="chat-bar-label" title={point.label}>{point.label}</span>
      <div className="chat-bar-track" role="img" aria-label={`${point.label}: ${formatted(point.value, point.unit)}`} title={`${point.label}: ${formatted(point.value, point.unit)}`}>
        <div className="chat-bar-fill" style={{ width: `${Number(point.value) / max * 100}%` }} />
      </div>
      <strong>{formatted(point.value, point.unit)}</strong>
    </li>)}
  </ol>
}

function LineChart({ data }: { data: VisualizationData }) {
  if (!data.points.length) return <p className="chat-visual-empty">No recorded sales for this chart.</p>
  const width = 720
  const height = 260
  const left = 76
  const right = 20
  const top = 20
  const bottom = 45
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const maximum = Math.max(1, ...data.points.map((point) => Number(point.value)))
  const positions = data.points.map((point, index) => ({
    point,
    x: left + (data.points.length === 1 ? plotWidth / 2 : index * plotWidth / (data.points.length - 1)),
    y: top + plotHeight * (1 - Number(point.value) / maximum),
  }))
  const step = Math.max(1, Math.ceil(data.points.length / 6))
  return <div className="chat-line-wrap">
    <svg className="chat-line" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Trend from ${formatDate(data.start_date)} to ${formatDate(data.end_date)}. Total ${formatted(data.total, data.points[0].unit)}.`}>
      {[0, 0.5, 1].map((fraction) => {
        const y = top + plotHeight * (1 - fraction)
        return <g key={fraction}>
          <line x1={left} y1={y} x2={width - right} y2={y} className="chart-grid" />
          <text x={left - 10} y={y + 4} textAnchor="end" className="chart-label">{data.metric === 'revenue_sek' ? formatMoney(maximum * fraction) : formatNumber(Math.round(maximum * fraction))}</text>
        </g>
      })}
      <polyline points={positions.map(({ x, y }) => `${x},${y}`).join(' ')} fill="none" className="chart-line" />
      {positions.map(({ point, x, y }, index) => <g key={point.key}>
        <circle cx={x} cy={y} r="4" className="chart-point" tabIndex={0}>
          <title>{`${formatDate(point.label)}: ${formatted(point.value, point.unit)}`}</title>
        </circle>
        {(index % step === 0 || index === positions.length - 1) && <text x={x} y={height - 12} textAnchor="middle" className="chart-label">{formatDate(point.label)}</text>}
      </g>)}
    </svg>
    <p className="sr-only">{data.points.map((point) => `${point.label}: ${formatted(point.value, point.unit)}. `)}</p>
  </div>
}

function PieChart({ data }: { data: VisualizationData }) {
  const total = Number(data.total)
  const points = data.points.filter((point) => Number(point.value) > 0)
  if (!total || !points.length) return <p className="chat-visual-empty">No recorded sales for this chart.</p>
  const circumference = 2 * Math.PI * 70
  let used = 0
  return <div className="chat-pie-layout">
    <svg viewBox="0 0 200 200" className="chat-pie" role="img" aria-label={`Distribution of ${formatted(data.total, points[0].unit)}`}>
      {points.map((point, index) => {
        const length = Number(point.value) / total * circumference
        const offset = -used
        used += length
        return <circle key={point.key} cx="100" cy="100" r="70" fill="none" stroke={pieColors[index % pieColors.length]} strokeWidth="42" strokeDasharray={`${length} ${circumference - length}`} strokeDashoffset={offset} transform="rotate(-90 100 100)" tabIndex={0}>
          <title>{`${point.label}: ${formatted(point.value, point.unit)} (${point.percentage}%)`}</title>
        </circle>
      })}
    </svg>
    <ul className="chat-pie-legend">{points.map((point, index) => <li key={point.key}>
      <span className="chat-pie-swatch" style={{ backgroundColor: pieColors[index % pieColors.length] }} />
      <span>{point.label}</span><strong>{point.percentage}%</strong>
      <small>{formatted(point.value, point.unit)}</small>
    </li>)}</ul>
  </div>
}

export const ChatChart = memo(function ChatChart({ block }: { block: ChartBlock }) {
  return <section className="chat-visual" aria-label={block.title}>
    <div className="chat-visual-heading"><h2>{block.title}</h2><span>{block.config.unit}</span></div>
    <AnalysisScope startDate={block.data.start_date} endDate={block.data.end_date} brands={block.data.brands} filters={block.data.filters} />
    {block.chart_type === 'bar' ? <BarChart data={block.data} /> : block.chart_type === 'line' ? <LineChart data={block.data} /> : <PieChart data={block.data} />}
    <p className="chat-visual-note">Total: {formatted(block.data.total, block.config.unit)}</p>
    {block.data.truncated && <p className="chat-visual-note">Showing the largest categories{block.chart_type === 'pie' ? '; the rest are grouped as Other' : ''}.</p>}
  </section>
})

function tableCell(value: string | number | null, format: TableBlock['columns'][number]['format']): string {
  if (value === null) return 'Unavailable'
  if (format === 'currency') return formatMoney(value)
  if (format === 'number') return formatNumber(Number(value))
  if (format === 'percent') return `${value}%`
  return String(value)
}

export const ChatTable = memo(function ChatTable({ block }: { block: TableBlock }) {
  return <section className="chat-visual" aria-label={block.title}>
    <div className="chat-visual-heading"><h2>{block.title}</h2></div>
    <AnalysisScope startDate={block.period.start_date} endDate={block.period.end_date} brands={block.brands} filters={block.filters} />
    {block.rows.length ? <div className="chat-table-wrap"><table className="chat-table">
      <thead><tr>{block.columns.map((column) => <th key={column.key} scope="col">{column.label}</th>)}</tr></thead>
      <tbody>{block.rows.map((row) => <tr key={row.key}>{row.cells.map((cell, index) => <td key={block.columns[index].key}>{tableCell(cell, block.columns[index].format)}</td>)}</tr>)}</tbody>
    </table></div> : <p className="chat-visual-empty">No recorded sales for this table.</p>}
    {block.truncated && <p className="chat-visual-note">Showing the first {block.rows.length} rows.</p>}
  </section>
})
