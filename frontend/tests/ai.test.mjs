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
