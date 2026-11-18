import assert from 'node:assert/strict'
import { test } from 'node:test'

import { askQuestion } from '../src/ai.ts'

test('sends the question, session cookie, and CSRF token to FastAPI', async () => {
  const originalFetch = globalThis.fetch
  let request
  globalThis.fetch = async (url, init) => {
    request = { url, init }
    return Response.json({
      status: 'answered',
      answer: 'Fjällkraft sold SEK 123.00 and 2 units.',
      summary: {
        start_date: '2026-04-01',
        end_date: '2026-06-30',
        brands: ['Fjällkraft'],
        revenue_sek: '123.00',
        units_sold: 2,
      },
    })
  }
  try {
    const answer = await askQuestion('Sales in Q2 2026?', 'demo-csrf')
    assert.equal(request.url, '/api/ai/ask')
    assert.equal(request.init.method, 'POST')
    assert.equal(request.init.credentials, 'same-origin')
    assert.equal(request.init.headers['X-CSRF-Token'], 'demo-csrf')
    assert.deepEqual(JSON.parse(request.init.body), { question: 'Sales in Q2 2026?' })
    assert.equal(answer.summary.revenue_sek, '123.00')
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('shows the configuration error from FastAPI when the key is absent', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => Response.json(
    { detail: 'Gemini is not configured. Add GEMINI_API_KEY.' },
    { status: 503 },
  )
  try {
    await assert.rejects(askQuestion('Sales in Q2 2026?', 'demo-csrf'), /GEMINI_API_KEY/)
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('rejects malformed API answers', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => Response.json({
    status: 'answered', answer: 'fake', summary: { revenue_sek: 42 },
  })
  try {
    await assert.rejects(
      askQuestion('Sales in Q2 2026?', 'demo-csrf'),
      /unexpected sales summary/,
    )
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('accepts ordered text, chart, and table blocks with verified numeric data', async () => {
  const { parseQuestionResponse } = await import('../src/ai.ts')
  const data = {
    chart_type: 'bar', metric: 'revenue_sek', group_by: 'store',
    start_date: '2026-04-01', end_date: '2026-06-30',
    brands: ['Fjällkraft'], filters: {},
    points: [{ key: 'S01', label: 'Stockholm', value: '123.00', unit: 'SEK', percentage: null }],
    total: '123.00', truncated: false,
  }
  const response = parseQuestionResponse({
    status: 'answered', answer: 'Revenue by store.', summary: null, context_token: 'signed',
    blocks: [
      { type: 'text', content: 'Revenue by store.' },
      { type: 'chart', chart_type: 'bar', title: 'Revenue by store', data, config: { x_label: 'Store', y_label: 'Revenue', unit: 'SEK' } },
      { type: 'table', title: 'Revenue by store', columns: [{ key: 'value', label: 'Revenue', format: 'currency' }], rows: [{ key: 'S01', cells: ['123.00'] }], period: { start_date: '2026-04-01', end_date: '2026-06-30' }, brands: ['Fjällkraft'], filters: {}, truncated: false },
    ],
  })
  assert.deepEqual(response.blocks.map((block) => block.type), ['text', 'chart', 'table'])
  assert.equal(response.context_token, 'signed')
  assert.throws(() => parseQuestionResponse({ ...response, blocks: [{ ...response.blocks[1], chart_type: 'scatter' }] }), /content block/)
  assert.throws(() => parseQuestionResponse({ ...response, blocks: [{ ...response.blocks[1], data: { ...data, points: [{ ...data.points[0], value: 'NaN' }] } }] }), /chart data/)
  assert.throws(() => parseQuestionResponse({ ...response, blocks: [{ ...response.blocks[1], chart_type: 'pie', data: { ...data, chart_type: 'pie', total: '124.00', points: [{ ...data.points[0], percentage: '100.0' }] } }] }), /chart data/)
  const legacy = parseQuestionResponse({ status: 'answered', answer: 'Text only', summary: null })
  assert.deepEqual(legacy.blocks, [{ type: 'text', content: 'Text only' }])
})

test('sends signed context for a chart follow-up', async () => {
  const originalFetch = globalThis.fetch
  let request
  globalThis.fetch = async (_, init) => {
    request = init
    return Response.json({ status: 'answered', answer: 'Same data', summary: null })
  }
  try {
    await askQuestion('Show the same data as a table', 'demo-csrf', 'signed-context')
    assert.deepEqual(JSON.parse(request.body), {
      question: 'Show the same data as a table', context_token: 'signed-context',
    })
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('accepts validated structured business insight cards', async () => {
  const { parseQuestionResponse } = await import('../src/ai.ts')
  const insight = {
    title: 'Product performance needs review',
    insight_type: 'product_opportunity',
    supporting_metrics: [
      { label: 'Revenue change', value: '-25000.00', unit: 'SEK', context: 'Example product' },
    ],
    observation: 'Recorded revenue declined by SEK 25000.00 in the selected comparison.',
    business_impact: 'The change identifies a measurable product performance gap.',
    possible_explanation: 'Hypothesis only: the available data cannot establish a cause.',
    recommended_action: 'Review the product contribution breakdown against another period.',
  }
  const response = parseQuestionResponse({
    status: 'answered', answer: 'Verified analysis', summary: null,
    blocks: [{ type: 'text', content: 'Verified analysis' }, { type: 'insights', insights: [insight] }],
  })
  assert.deepEqual(response.blocks.map((block) => block.type), ['text', 'insights'])
  assert.equal(response.blocks[1].insights[0].supporting_metrics[0].value, '-25000.00')
  assert.throws(() => parseQuestionResponse({
    ...response,
    blocks: [{ type: 'insights', insights: [{ ...insight, supporting_metrics: [{ ...insight.supporting_metrics[0], value: 'invented' }] }] }],
  }), /content block/)
})
