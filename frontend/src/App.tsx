import { type FormEvent, useEffect, useState } from 'react'
import {
  type AuthState,
  type BrandInfo,
  getAuth,
  getBrands,
  login,
  logout,
} from './auth'
import { fetchHealth } from './health'

type ConnectionState = 'loading' | 'connected' | 'error'

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}

function App() {
  const [connectionState, setConnectionState] = useState<ConnectionState>('loading')
  const [auth, setAuth] = useState<AuthState | null>(null)
  const [brands, setBrands] = useState<BrandInfo[] | null>(null)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    fetchHealth(controller.signal)
      .then(() => setConnectionState('connected'))
      .catch((requestError: unknown) => {
        if (!(requestError instanceof DOMException && requestError.name === 'AbortError')) {
          setConnectionState('error')
        }
      })

    getAuth(controller.signal)
      .then(async (currentAuth) => {
        if (currentAuth) {
          setAuth(currentAuth)
          setBrands(await getBrands(controller.signal))
        }
      })
      .catch((requestError: unknown) => {
        if (!(requestError instanceof DOMException && requestError.name === 'AbortError')) {
          setError(errorMessage(requestError))
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setCheckingAuth(false)
      })

    return () => controller.abort()
  }, [])

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const currentAuth = await login(email, password)
      setAuth(currentAuth)
      setPassword('')
      setBrands(await getBrands())
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function handleLogout() {
    if (!auth) return
    setBusy(true)
    setError(null)
    try {
      await logout(auth.csrf_token)
      setAuth(null)
      setBrands(null)
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  const statusText = {
    loading: 'Checking API and database…',
    connected: 'API and database connected',
    error: 'API or database unavailable',
  }[connectionState]

  return (
    <main>
      <h1>Sales Insights</h1>
      <p className="intro">Supplier access to your assigned brands</p>
      <p role="status" className={`status status--${connectionState}`}>
        <span className="status__indicator" aria-hidden="true" />
        {statusText}
      </p>
      {checkingAuth ? (
        <p>Checking your session…</p>
      ) : auth ? (
        <section className="panel" aria-label="Your dashboard">
          <div className="panel__heading">
            <div>
              <h2>Welcome, {auth.user.full_name}</h2>
              <p>{auth.user.company} · {auth.user.role}</p>
            </div>
            <button type="button" onClick={handleLogout} disabled={busy}>Sign out</button>
          </div>
          <h3>Your brands</h3>
          {brands === null ? (
            <p>Could not load your brands. Refresh to try again.</p>
          ) : brands.length === 0 ? (
            <p>No brands are assigned to this account.</p>
          ) : (
            <ul className="brands">
              {brands.map((brand) => <li key={brand.brand_id}>{brand.brand_name}</li>)}
            </ul>
          )}
        </section>
      ) : (
        <section className="panel" aria-label="Sign in">
          <h2>Sign in</h2>
          <p>Use one of the demo-only accounts listed in the README.</p>
          <form onSubmit={handleLogin}>
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="username"
              required
            />
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
            <button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
          </form>
        </section>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </main>
  )
}

export default App
