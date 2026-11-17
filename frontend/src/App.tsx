import { useEffect, useState } from 'react'
import { fetchHealth } from './health'

type ConnectionState = 'loading' | 'connected' | 'error'

function App() {
  const [connectionState, setConnectionState] = useState<ConnectionState>('loading')

  useEffect(() => {
    const controller = new AbortController()

    fetchHealth(controller.signal)
      .then(() => setConnectionState('connected'))
      .catch((error: unknown) => {
        if (!(error instanceof DOMException && error.name === 'AbortError')) {
          setConnectionState('error')
        }
      })

    return () => controller.abort()
  }, [])

  const statusText = {
    loading: 'Checking API and database…',
    connected: 'API and database connected',
    error: 'API or database unavailable',
  }[connectionState]

  return (
    <main>
      <h1>Sales Insights</h1>
      <p>Local development foundation</p>
      <p role="status" className={`status status--${connectionState}`}>
        <span className="status__indicator" aria-hidden="true" />
        {statusText}
      </p>
    </main>
  )
}

export default App
