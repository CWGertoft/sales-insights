import assert from 'node:assert/strict'
import { test } from 'node:test'

import { getKpiPreferences, saveKpiPreferences } from '../src/kpiApi.ts'

const payload = {
  available: [
    ['total_revenue', 'Total revenue', 'Revenue', 'currency'],
    ['revenue_growth', 'Revenue change', 'Growth', 'percent'],
    ['units_sold', 'Units sold', 'Units', 'number'],
    ['active_stores', 'Active stores', 'Stores', 'number'],
  ].map(([kpi_id, label, description, format]) => ({ kpi_id, label, description, format })),
  selected: ['units_sold'],
  resolved: ['units_sold', 'total_revenue', 'revenue_growth', 'active_stores'],
}

test('loads and saves ordered KPI preferences with CSRF protection', async () => {
  const originalFetch = globalThis.fetch
  const requests = []
  globalThis.fetch = async (url, init = {}) => {
    requests.push({ url, init })
    return Response.json(payload)
  }
  try {
    const loaded = await getKpiPreferences()
    assert.deepEqual(loaded.resolved, payload.resolved)
    await saveKpiPreferences(['units_sold'], 'demo-csrf')
    assert.equal(requests[1].init.method, 'PUT')
    assert.equal(requests[1].init.headers['X-CSRF-Token'], 'demo-csrf')
    assert.deepEqual(JSON.parse(requests[1].init.body), { kpi_ids: ['units_sold'] })
  } finally {
    globalThis.fetch = originalFetch
  }
})
