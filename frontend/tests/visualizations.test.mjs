import assert from 'node:assert/strict'
import { test } from 'node:test'
import { build } from 'esbuild'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

const compiled = await build({
  entryPoints: ['src/ChatVisualization.tsx'], bundle: true,
  platform: 'node', format: 'esm', write: false, jsx: 'automatic',
})
const { ChatChart, ChatTable } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled.outputFiles[0].text).toString('base64')}`
)

const base = {
  metric: 'revenue_sek', group_by: 'store', start_date: '2026-04-01',
  end_date: '2026-06-30', brands: ['Fjällkraft'], filters: {},
  total: '300.00', truncated: false,
  points: [
    { key: 'S01', label: 'Stockholm', value: '200.00', unit: 'SEK', percentage: '66.7' },
    { key: 'S02', label: 'Göteborg', value: '100.00', unit: 'SEK', percentage: '33.3' },
  ],
}

function renderChart(chart_type, data = base) {
  return renderToStaticMarkup(React.createElement(ChatChart, {
    block: {
      type: 'chart', title: 'Revenue by store', chart_type,
      data: { ...data, chart_type },
      config: { x_label: 'Store', y_label: 'Revenue', unit: 'SEK' },
    },
  }))
}

test('renders bar values, labels, and source period', () => {
  const html = renderChart('bar')
  assert.match(html, /chat-bars/)
  assert.match(html, /Stockholm/)
  assert.match(html, /Göteborg/)
  assert.match(html, /2026/)
  assert.match(html, /300/)
})

test('renders a chronological line with zero-sales interval', () => {
  const html = renderChart('line', {
    ...base, group_by: 'month',
    points: [
      { key: '2026-04-01', label: '2026-04-01', value: '200.00', unit: 'SEK' },
      { key: '2026-05-01', label: '2026-05-01', value: '0.00', unit: 'SEK' },
      { key: '2026-06-01', label: '2026-06-01', value: '100.00', unit: 'SEK' },
    ],
  })
  assert.match(html, /chat-line/)
  assert.match(html, /2026-05-01/)
  assert.match(html, /polyline/)
})

test('renders pie percentages and multiple chart messages', () => {
  const pie = renderChart('pie')
  assert.match(pie, /chat-pie-legend/)
  assert.match(pie, /66\.7%/)
  const conversation = renderToStaticMarkup(React.createElement('div', null,
    React.createElement(ChatChart, { block: { type: 'chart', chart_type: 'bar', title: 'First', data: { ...base, chart_type: 'bar' }, config: { unit: 'SEK' } } }),
    React.createElement(ChatChart, { block: { type: 'chart', chart_type: 'pie', title: 'Second', data: { ...base, chart_type: 'pie' }, config: { unit: 'SEK' } } }),
  ))
  assert.match(conversation, /First/)
  assert.match(conversation, /Second/)
})

test('renders a formatted table and an empty state', () => {
  const block = {
    type: 'table', title: 'Store performance',
    columns: [
      { key: 'name', label: 'Store', format: 'text' },
      { key: 'revenue', label: 'Revenue', format: 'currency' },
      { key: 'share', label: 'Share', format: 'percent' },
    ],
    rows: [{ key: 'S01', cells: ['Stockholm', '200.00', '66.7'] }],
    period: { start_date: '2026-04-01', end_date: '2026-06-30' },
    brands: ['Fjällkraft'], filters: {}, truncated: false,
  }
  const html = renderToStaticMarkup(React.createElement(ChatTable, { block }))
  assert.match(html, /<table/)
  assert.match(html, /Stockholm/)
  assert.match(html, /66\.7%/)
  const empty = renderToStaticMarkup(React.createElement(ChatTable, { block: { ...block, rows: [] } }))
  assert.match(empty, /No recorded sales/)
  assert.match(renderChart('bar', { ...base, points: [], total: '0.00' }), /No recorded sales/)
})
