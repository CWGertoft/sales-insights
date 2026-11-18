import { useEffect, useState } from 'react'
import { ApiError } from './auth'
import {
  getKpiPreferences,
  type KpiPreferences,
  resetKpiPreferences,
  saveKpiPreferences,
} from './kpiApi'

const EMPTY_SLOTS = ['', '', '', '']

function slotsFor(preferences: KpiPreferences): string[] {
  return [...preferences.selected, ...EMPTY_SLOTS].slice(0, 4)
}

export function DashboardKpiSettings({
  open,
  csrfToken,
  onSaved,
  onSessionExpired,
}: {
  open: boolean
  csrfToken: string
  onSaved: () => void
  onSessionExpired: () => void
}) {
  const [preferences, setPreferences] = useState<KpiPreferences | null>(null)
  const [slots, setSlots] = useState<string[]>(EMPTY_SLOTS)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    setError(null)
    setMessage(null)
    getKpiPreferences(controller.signal)
      .then((result) => {
        setPreferences(result)
        setSlots(slotsFor(result))
      })
      .catch((requestError: unknown) => {
        if (requestError instanceof DOMException && requestError.name === 'AbortError') return
        if (requestError instanceof ApiError && requestError.status === 401) onSessionExpired()
        else setError('Could not load dashboard KPI settings.')
      })
    return () => controller.abort()
  }, [open, onSessionExpired])

  function updateSlot(index: number, value: string) {
    setSlots((current) => {
      const next = current.map((item, itemIndex) => itemIndex === index ? value : item)
      return [...next.filter(Boolean), ...EMPTY_SLOTS].slice(0, 4)
    })
    setMessage(null)
  }

  async function save() {
    if (!preferences || busy) return
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const result = await saveKpiPreferences(slots.filter(Boolean), csrfToken)
      setPreferences(result)
      setSlots(slotsFor(result))
      setMessage('Dashboard KPIs saved.')
      onSaved()
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 401) onSessionExpired()
      else setError(requestError instanceof Error ? requestError.message : 'Could not save dashboard KPIs.')
    } finally {
      setBusy(false)
    }
  }

  async function reset() {
    if (busy) return
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const result = await resetKpiPreferences(csrfToken)
      setPreferences(result)
      setSlots(slotsFor(result))
      setMessage('Default dashboard KPIs restored.')
      onSaved()
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 401) onSessionExpired()
      else setError(requestError instanceof Error ? requestError.message : 'Could not reset dashboard KPIs.')
    } finally {
      setBusy(false)
    }
  }

  if (!preferences) return error
    ? <p className="field-error" role="alert">{error}</p>
    : <p className="loading-inline" role="status">Loading KPI settings…</p>
  const labels = new Map(preferences.available.map((item) => [item.kpi_id, item.label]))

  return <section className="kpi-settings" aria-labelledby="kpi-settings-title">
    <div><h3 id="kpi-settings-title">Dashboard KPIs</h3><p>Choose up to four metrics. Empty positions are filled with defaults.</p></div>
    <div className="kpi-slot-list">
      {slots.map((selected, index) => <div className="field" key={index}>
        <label htmlFor={`kpi-slot-${index}`}>Position {index + 1}</label>
        <select id={`kpi-slot-${index}`} value={selected} disabled={index > 0 && !slots[index - 1]} onChange={(event) => updateSlot(index, event.target.value)}>
          <option value="">Use a default metric</option>
          {preferences.available.map((item) => <option
            value={item.kpi_id}
            key={item.kpi_id}
            disabled={slots.some((value, itemIndex) => itemIndex !== index && value === item.kpi_id)}
          >{item.label}</option>)}
        </select>
      </div>)}
    </div>
    <p className="kpi-resolution">Current dashboard: {preferences.resolved.map((id) => labels.get(id) ?? id).join(' · ')}</p>
    {error && <p className="field-error" role="alert">{error}</p>}
    {message && <p className="settings-success" role="status">{message}</p>}
    <div className="settings-actions"><button type="button" className="text-button" disabled={busy} onClick={reset}>Reset to defaults</button><button type="button" className="primary-button" disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Save KPIs'}</button></div>
  </section>
}
