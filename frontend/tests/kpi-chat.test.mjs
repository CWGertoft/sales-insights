import assert from 'node:assert/strict'
import { test } from 'node:test'
import { build } from 'esbuild'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { askQuestion, parseQuestionResponse } from '../src/ai.ts'
import { createKpiPrefill } from '../src/kpiExplanation.ts'

const compiled = await build({
  entryPoints: ['src/App.tsx'], bundle: true,
  platform: 'node', format: 'esm', write: false, jsx: 'automatic',
})
const { AssistantMessage } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled.outputFiles[0].text).toString('base64')}`
)

const filters = {
  start_date: '2026-04-01', end_date: '2026-06-30',
  brand_id: 'B01', product_id: 'P001', store_id: 'S01', region: 'North',
}
const card = {
  kpi_id: 'revenue_growth', label: 'Revenue change', format: 'percent',
  value: '12345', detail: 'Display only', explanation_prompt: 'Explain this revenue change.',
}

test('KPI prefill is editable, retains exact selected filters, and makes no request', () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = () => { throw new Error('Prefill must never request analytics') }
  try {
    const prefill = createKpiPrefill(card, filters, 'source-session', 'Display labels')
    assert.equal(prefill.question, card.explanation_prompt)
    assert.equal(prefill.displayScope, 'Display labels')
    assert.deepEqual(prefill.context, {
      ...filters, kpi_id: 'revenue_growth', session_binding: 'source-session',
      date_inclusivity: 'inclusive', comparison: 'preceding_equal_length',
    })
    prefill.question = 'Compare B03 in Q1 2026 instead.'
    assert.equal(prefill.context.brand_id, 'B01') // Backend resolves the explicit override.
    assert.equal('value' in prefill.context, false)
    assert.equal(createKpiPrefill({ ...card, explanation_prompt: null }, filters, 'session', ''), null)
  } finally { globalThis.fetch = originalFetch }
})

test('submit sends KPI context separately from prose and omits stale conversation token', async () => {
  const originalFetch = globalThis.fetch
  let request
  globalThis.fetch = async (_, init) => {
    request = JSON.parse(init.body)
    return Response.json({ status: 'answered', answer: 'Verified', context_token: 'new-signed-token' })
  }
  try {
    const prefill = createKpiPrefill(card, filters, 'source-session', '')
    await askQuestion('Edited question', 'source-session', 'unrelated-prior-chat', prefill.context)
    assert.deepEqual(request, { question: 'Edited question', kpi_context: prefill.context })
  } finally { globalThis.fetch = originalFetch }
})

test('suggestions and exact applied scope stay on the associated response with accessible disabled buttons', () => {
  const response = parseQuestionResponse({
    status: 'answered', answer: 'Verified', context_token: 'message-specific-token',
    suggested_followups: ['Compare store performance over this same interval.', 'Show those products in a bar chart.'],
    applied_scope: {
      start_date: '2026-04-01', end_date: '2026-06-30', date_inclusivity: 'inclusive',
      brands: ['Fjällkraft'], filters: { brand_id: 'B01' },
      previous_start_date: '2025-12-31', previous_end_date: '2026-03-31',
    },
  })
  const html = renderToStaticMarkup(React.createElement(AssistantMessage, { response, asking: true, onFollowup: () => {} }))
  assert.match(html, /Suggested follow-up questions/)
  assert.match(html, /<button type="button" disabled=""/)
  assert.match(html, /Show those products in a bar chart/)
  assert.match(html, /Analysis scope/)
  assert.match(html, /Comparison period/)
  assert.match(html, /preceding equal-length/)
  assert.match(html, /<time dateTime="2025-12-31">31 dec\. 2025<\/time> – <time dateTime="2026-03-31">31 mars 2026<\/time>/)
  assert.match(html, /inclusive/)
  assert.equal(response.context_token, 'message-specific-token')
})

test('errors, unsupported, empty, missing context and malformed suggestions cannot render actions', () => {
  for (const status of ['empty', 'unsupported']) {
    assert.deepEqual(parseQuestionResponse({
      status, answer: 'No evidence', context_token: 'token', suggested_followups: ['Show a chart'],
    }).suggested_followups, [])
  }
  assert.deepEqual(parseQuestionResponse({ status: 'answered', answer: 'Legacy response' }).suggested_followups, [])
  for (const suggestions of [['Repeat', 'Repeat'], [''], [42], ['One', 'Two', 'Three', 'Four']]) {
    assert.throws(() => parseQuestionResponse({
      status: 'answered', answer: 'Verified', suggested_followups: suggestions,
    }), /follow-ups/)
  }
})

test('overview reuses brand chips and formats only exact structured dates and metrics', () => {
  const response = parseQuestionResponse({
    status: 'answered', answer: 'Verified',
    summary: {
      start_date: '2026-04-01', end_date: '2026-06-30', brands: ['Fjällkraft'],
      revenue_sek: '1154479.00', units_sold: 14803,
    },
    applied_scope: {
      start_date: '2026-04-01', end_date: '2026-06-30', date_inclusivity: 'inclusive',
      brands: ['Fjällkraft'], filters: {}, previous_start_date: null, previous_end_date: null,
    },
    blocks: [{ type: 'text', content: 'From 2026-04-01 to 2026-06-30: SEK 1154479.00 and 14803 units. Other reported values: SEK 1154479.001 and SEK 77.99.' }],
  })
  const original = structuredClone(response)
  const html = renderToStaticMarkup(React.createElement(AssistantMessage, { response, asking: false, onFollowup: () => {} }))
  assert.equal((html.match(/class="scope-chip"/g) ?? []).length, 2)
  assert.match(html, /<strong>1[\s\u00a0]154[\s\u00a0]479[\s\u00a0]kr<\/strong>/)
  assert.match(html, /<strong>14[\s\u00a0]803 units<\/strong>/)
  assert.match(html, /1 apr\./)
  assert.match(html, /30 juni 2026/)
  assert.match(html, /SEK 1154479\.001 and SEK 77\.99/)
  assert.match(html, /<details class="applied-scope"[^>]*open=""><summary>/)
  assert.deepEqual(response, original)
})

test('overview preserves structured currency fractions without rewriting plain replies', () => {
  const summary = { start_date: '2026-04-01', end_date: '2026-06-30', brands: ['Fjällkraft'], revenue_sek: '77.99', units_sold: 0 }
  const response = parseQuestionResponse({ status: 'answered', answer: 'SEK 77.99', summary })
  const html = renderToStaticMarkup(React.createElement(AssistantMessage, { response, asking: false, onFollowup: () => {} }))
  assert.match(html, /<strong>77,99[\s\u00a0]kr<\/strong>/)
  const plain = parseQuestionResponse({ status: 'answered', answer: 'Plain reply: SEK 77.99 and 2026-04-01.' })
  const plainHtml = renderToStaticMarkup(React.createElement(AssistantMessage, { response: plain, asking: false, onFollowup: () => {} }))
  assert.match(plainHtml, /Plain reply: SEK 77\.99 and 2026-04-01\./)
  assert.doesNotMatch(plainHtml, /response-overview|<strong>|scope-chip/)
})

test('role-specific table and chart responses format their overview without changing results', () => {
  const content = 'Largest store revenue increases for 2026-04-01 to 2026-06-30: Handlarn Borås: SEK 66931.00, change SEK 55278.00 (474.4%); Butik Nord Luleå: SEK 74291.00, change SEK 33596.00 (82.6%); Chart total: SEK 77.99.'
  const response = parseQuestionResponse({
    status: 'answered', answer: content, blocks: [
      { type: 'text', content },
      {
        type: 'table', title: 'Store performance',
        columns: [
          { key: 'label', label: 'Store', format: 'text' },
          { key: 'revenue', label: 'Revenue (SEK)', format: 'currency' },
          { key: 'change', label: 'Change (SEK)', format: 'currency' },
          { key: 'change_percent', label: 'Change (%)', format: 'percent' },
        ],
        rows: [
          { key: 'S01', cells: ['Handlarn Borås', '66931.00', '55278.00', '474.4'] },
          { key: 'S02', cells: ['Butik Nord Luleå', '74291.00', '33596.00', '82.6'] },
        ],
        period: { start_date: '2026-04-01', end_date: '2026-06-30' }, brands: ['Fjällkraft'], filters: {}, truncated: false,
      },
      {
        type: 'chart', chart_type: 'bar', title: 'Revenue by brand',
        data: { chart_type: 'bar', metric: 'revenue_sek', group_by: 'brand', start_date: '2026-04-01', end_date: '2026-06-30', brands: ['Fjällkraft'], filters: {}, points: [{ key: 'B01', label: 'Fjällkraft', value: '77.99', unit: 'SEK', percentage: null }], total: '77.99', truncated: false },
        config: { x_label: 'Brand', y_label: 'Revenue', unit: 'SEK' },
      },
    ],
  })
  const original = structuredClone(response)
  const html = renderToStaticMarkup(React.createElement(AssistantMessage, { response, asking: false, onFollowup: () => {} }))
  const overview = html.slice(0, html.indexOf('<section class="chat-visual"'))
  assert.match(overview, /class="scope-chip">Fjällkraft/)
  assert.match(overview, /<strong>66[\s\u00a0]931[\s\u00a0]kr<\/strong>/)
  assert.match(overview, /<strong>55[\s\u00a0]278[\s\u00a0]kr<\/strong>/)
  assert.match(overview, /<strong>474,4 %<\/strong>/)
  assert.match(overview, /<strong>82,6 %<\/strong>/)
  assert.match(overview, /<strong>77,99[\s\u00a0]kr<\/strong>/)
  assert.equal((overview.match(/<p>/g) ?? []).length, 3)
  assert.match(html, /<table/)
  assert.match(html, /chat-bars/)
  assert.deepEqual(response, original)
})
