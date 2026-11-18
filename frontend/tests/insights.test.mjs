import assert from 'node:assert/strict'
import { test } from 'node:test'
import { build } from 'esbuild'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

const compiled = await build({
  entryPoints: ['src/InsightCards.tsx'], bundle: true,
  platform: 'node', format: 'esm', write: false, jsx: 'automatic',
})
const { InsightCards } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled.outputFiles[0].text).toString('base64')}`
)

test('renders every structured insight section and verified supporting metric', () => {
  const html = renderToStaticMarkup(React.createElement(InsightCards, { insights: [{
    title: 'Store performance gap', insight_type: 'store_performance_gap',
    supporting_metrics: [{ label: 'Current revenue', value: '125000.00', unit: 'SEK', context: 'Nord Store' }],
    observation: 'Nord Store recorded the leading verified revenue.',
    business_impact: 'The result identifies an area for management review.',
    possible_explanation: 'Hypothesis only: sales data cannot establish cause.',
    recommended_action: 'Compare the store breakdown with another period.',
  }] }))
  assert.match(html, /Store performance gap/)
  assert.match(html, /Observation/)
  assert.match(html, /Business impact/)
  assert.match(html, /Possible explanation/)
  assert.match(html, /Recommended action/)
  assert.match(html, /125[\s\u00a0]?000/)
  assert.match(html, /Nord Store/)
})
