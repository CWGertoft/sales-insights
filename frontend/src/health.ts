export type HealthStatus = {
  status: 'ok' | 'error'
  database: 'connected' | 'unavailable'
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthStatus> {
  const response = await fetch('/api/health', { signal })
  if (!response.ok) {
    throw new Error('The API or database is unavailable.')
  }

  const result: unknown = await response.json()
  if (
    typeof result !== 'object' ||
    result === null ||
    !('status' in result) ||
    result.status !== 'ok' ||
    !('database' in result) ||
    result.database !== 'connected'
  ) {
    throw new Error('The API returned an unexpected health status.')
  }

  return { status: result.status, database: result.database }
}
