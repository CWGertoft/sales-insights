import { type FormEvent, type RefObject, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { type AuthState, ApiError, getAuth, login, logout } from './auth'
import { askQuestion, type QuestionResponse } from './ai'
import { ChatChart, ChatTable } from './ChatVisualization'
import { DashboardKpiSettings } from './DashboardKpiSettings'
import { InsightCards } from './InsightCards'
import { Dashboard } from './SalesDashboard'
import { formatDate, formatMoney, formatNumber } from './dashboardApi'
import { fetchHealth } from './health'

type ConnectionState = 'loading' | 'connected' | 'error'
type ChatEntry = {
  id: number
  role: 'user' | 'assistant'
  text: string
  response?: QuestionResponse
}
type ChatSession = {
  id: number
  title: string
  createdAt: number
  messages: ChatEntry[]
  error: string | null
  errorStatus: number | null
}

const historyDate = new Intl.DateTimeFormat('sv-SE', {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
})

const ROLE_QUESTIONS: Record<string, string[]> = {
  product_manager: [
    'Which products are underperforming?',
    'What are our fastest-growing products?',
    'How has our product mix changed?',
  ],
  key_account_manager: [
    'Which stores generate the most revenue?',
    'Which stores are growing fastest?',
    'Which stores need attention?',
  ],
  brand_manager: [
    'How are our brands performing?',
    'Which brands contribute most to sales?',
    'What are the main brand performance trends?',
  ],
  sales_manager: [
    'How are our overall sales performing?',
    'Which stores are performing best?',
    'What are the biggest business opportunities?',
  ],
  generic: [
    'How are our overall sales performing?',
    'Which products generate the most revenue?',
    'Which stores are performing best?',
  ],
}

function roleQuestions(role: string): string[] {
  const normalized = role.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase()
  if (normalized === 'produktchef' || normalized === 'product manager') return ROLE_QUESTIONS.product_manager
  if (normalized === 'key account manager') return ROLE_QUESTIONS.key_account_manager
  if (normalized === 'brand manager') return ROLE_QUESTIONS.brand_manager
  if (normalized === 'forsaljningschef' || normalized === 'sales manager') return ROLE_QUESTIONS.sales_manager
  return ROLE_QUESTIONS.generic
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}

function CloseIcon() {
  return <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M5 5 19 19M19 5 5 19" /></svg>
}

function QuestionComposer({ question, setQuestion, onSubmit, asking, composerRef }: {
  question: string
  setQuestion: (value: string) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  asking: boolean
  composerRef: RefObject<HTMLFormElement | null>
}) {
  return <form className="composer-glow" onSubmit={onSubmit} ref={composerRef}>
    <div className="composer">
      <label className="sr-only" htmlFor="sales-question">Ask a sales question</label>
      <input
        id="sales-question"
        type="text"
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        placeholder="Ask anything about your sales..."
        maxLength={1000}
        required
      />
      <button type="submit" aria-label="Send question" disabled={asking || !question.trim()}>
        <svg viewBox="0 0 24 24" width="25" height="25" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 12h15m-6-6 6 6-6 6" /></svg>
      </button>
    </div>
  </form>
}

function AssistantMessage({ response }: { response: QuestionResponse }) {
  return <div className="chat-answer">
    {response.blocks.map((block, index) => block.type === 'text'
      ? <p key={index}>{block.content}</p>
      : block.type === 'chart'
        ? <ChatChart key={index} block={block} />
        : block.type === 'table'
          ? <ChatTable key={index} block={block} />
          : <InsightCards key={index} insights={block.insights} />)}
    {response.summary && <dl className="answer-facts">
      <div><dt>Revenue</dt><dd>{formatMoney(response.summary.revenue_sek)}</dd></div>
      <div><dt>Units sold</dt><dd>{formatNumber(response.summary.units_sold)}</dd></div>
      <div><dt>Period</dt><dd>{formatDate(response.summary.start_date)} – {formatDate(response.summary.end_date)}</dd></div>
      <div><dt>Brands</dt><dd>{response.summary.brands.join(', ') || 'None assigned'}</dd></div>
    </dl>}
  </div>
}

function App() {
  const [connectionState, setConnectionState] = useState<ConnectionState>('loading')
  const [auth, setAuth] = useState<AuthState | null>(null)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [chatSessions, setChatSessions] = useState<ChatSession[]>([])
  const [activeChatId, setActiveChatId] = useState<number | null>(null)
  const [chatOpen, setChatOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [dashboardRefreshKey, setDashboardRefreshKey] = useState(0)
  const settingsDialog = useRef<HTMLDialogElement>(null)
  const historyDialog = useRef<HTMLDialogElement>(null)
  const profileMenu = useRef<HTMLDetailsElement>(null)
  const composerRef = useRef<HTMLFormElement>(null)
  const chatMessagesRef = useRef<HTMLDivElement>(null)
  const previousComposerRect = useRef<DOMRect | null>(null)
  const messageId = useRef(0)
  const sessionId = useRef(0)
  const requestInFlight = useRef(false)

  const changeChatView = useCallback((open: boolean) => {
    previousComposerRect.current = composerRef.current?.getBoundingClientRect() ?? null
    setChatOpen(open)
  }, [])

  const clearSession = useCallback(() => {
    setAuth(null)
    setQuestion('')
    setChatSessions([])
    setActiveChatId(null)
    setChatOpen(false)
    setSettingsOpen(false)
    setHistoryOpen(false)
  }, [])

  useLayoutEffect(() => {
    const from = previousComposerRect.current
    const composer = composerRef.current
    previousComposerRect.current = null
    if (!from || !composer || !composer.animate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const to = composer.getBoundingClientRect()
    const offsetX = from.left - to.left
    const offsetY = from.top - to.top
    if (Math.abs(offsetX) < 1 && Math.abs(offsetY) < 1) return
    const animation = composer.animate(
      [{ transform: `translate(${offsetX}px, ${offsetY}px)` }, { transform: 'translate(0, 0)' }],
      { duration: 440, easing: 'cubic-bezier(.22, 1, .36, 1)' },
    )
    return () => animation.cancel()
  }, [chatOpen])

  useEffect(() => {
    const transcript = chatMessagesRef.current
    if (chatOpen && transcript) transcript.scrollTop = transcript.scrollHeight
  }, [chatOpen, activeChatId, chatSessions, asking])

  useEffect(() => {
    const dialog = settingsDialog.current
    if (!dialog) return
    if (settingsOpen && !dialog.open) {
      dialog.showModal()
      dialog.querySelector('button')?.focus()
    }
    if (!settingsOpen && dialog.open) dialog.close()
  }, [settingsOpen])

  useEffect(() => {
    const dialog = historyDialog.current
    if (!dialog) return
    if (historyOpen && !dialog.open) {
      dialog.showModal()
      dialog.querySelector('button')?.focus()
    }
    if (!historyOpen && dialog.open) dialog.close()
  }, [historyOpen])

  useEffect(() => {
    function handleEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return
      // Let the browser close the topmost native dialog first.
      if (document.querySelector('dialog[open]')) return
      if (profileMenu.current?.open) {
        profileMenu.current.open = false
        profileMenu.current.querySelector('summary')?.focus()
        event.preventDefault()
      } else if (chatOpen) {
        changeChatView(false)
        setActiveChatId(null)
        setQuestion('')
        event.preventDefault()
      }
    }
    window.addEventListener('keydown', handleEscape)
    return () => window.removeEventListener('keydown', handleEscape)
  }, [chatOpen, changeChatView])

  useEffect(() => {
    const controller = new AbortController()
    fetchHealth(controller.signal)
      .then(() => setConnectionState('connected'))
      .catch((requestError: unknown) => {
        if (!(requestError instanceof DOMException && requestError.name === 'AbortError')) setConnectionState('error')
      })
    getAuth(controller.signal)
      .then((currentAuth) => { if (currentAuth) setAuth(currentAuth) })
      .catch((requestError: unknown) => {
        if (!(requestError instanceof DOMException && requestError.name === 'AbortError')) setError(errorMessage(requestError))
      })
      .finally(() => { if (!controller.signal.aborted) setCheckingAuth(false) })
    return () => controller.abort()
  }, [])

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setAuth(await login(email, password))
      setPassword('')
      setChatSessions([])
      setActiveChatId(null)
      setChatOpen(false)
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
      clearSession()
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 401) clearSession()
      else setError(errorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function submitQuestion(submitted: string) {
    if (!auth || !submitted || requestInFlight.current) return
    requestInFlight.current = true
    const targetChatId = activeChatId ?? ++sessionId.current
    const previousSession = chatSessions.find((session) => session.id === targetChatId)
    const retrying = Boolean(
      previousSession?.error &&
      previousSession.messages.at(-1)?.role === 'user' &&
      previousSession.messages.at(-1)?.text === submitted,
    )
    const entry: ChatEntry = { id: ++messageId.current, role: 'user', text: submitted }
    setChatSessions((current) => activeChatId === null
      ? [{ id: targetChatId, title: submitted.slice(0, 72), createdAt: Date.now(), messages: [entry], error: null, errorStatus: null }, ...current]
      : current.map((session) => session.id === targetChatId
        ? { ...session, messages: retrying ? session.messages : [...session.messages, entry], error: null, errorStatus: null }
        : session))
    setActiveChatId(targetChatId)
    setQuestion('')
    setAsking(true)
    if (!chatOpen) changeChatView(true)
    try {
      const previousContext = previousSession?.errorStatus === 422
        ? null
        : previousSession?.messages.slice().reverse().find((message) => message.role === 'assistant')
          ?.response?.context_token
      const response = await askQuestion(submitted, auth.csrf_token, previousContext)
      const reply: ChatEntry = { id: ++messageId.current, role: 'assistant', text: response.answer, response }
      setChatSessions((current) => current.map((session) => session.id === targetChatId
        ? { ...session, messages: [...session.messages, reply] }
        : session))
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 401) clearSession()
      else {
        setQuestion(submitted)
        setChatSessions((current) => current.map((session) => session.id === targetChatId
          ? { ...session, error: errorMessage(requestError), errorStatus: requestError instanceof ApiError ? requestError.status : null }
          : session))
      }
    } finally {
      requestInFlight.current = false
      setAsking(false)
    }
  }

  function handleQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submitQuestion(question.trim())
  }

  if (checkingAuth) return <div className="startup" role="status">Checking your session…</div>

  if (!auth) return <main className="login-page">
    <div className="wordmark">Solvigo<span>.</span></div>
    <section className="login-card" aria-label="Sign in">
      <h1>Welcome back.</h1><p>Sign in to explore the sales behind your brands.</p>
      <form onSubmit={handleLogin} className="login-form">
        <div className="field"><label htmlFor="email">Email address</label><input id="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="username" required /></div>
        <div className="field"><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required /></div>
        <button className="primary-button" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <p className="login-note">Use one of the demo-only accounts in the README.</p>
      {error && <p role="alert" className="field-error">{error}</p>}
    </section>
    <p className={`connection connection--${connectionState}`} role="status">{connectionState === 'connected' ? 'API and database connected' : connectionState === 'loading' ? 'Checking connection…' : 'API or database unavailable'}</p>
  </main>

  const firstName = auth.user.full_name.split(' ')[0]
  const activeChat = chatSessions.find((session) => session.id === activeChatId)

  return <div className="site-shell">
    <header className="site-header">
      <div className="wordmark">Solvigo<span>.</span></div>
      <div className="header-actions">
        <button className="history-trigger" type="button" disabled={chatSessions.length === 0 || asking} onClick={() => setHistoryOpen(true)}>History{chatSessions.length > 0 && <span>{chatSessions.length}</span>}</button>
        <details className="profile-menu" ref={profileMenu}>
          <summary aria-label={`Profile menu for ${auth.user.full_name}`}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="7" r="3.5" /><path d="M4 21v-2a8 8 0 0 1 16 0v2H4Z" /></svg>
            {firstName}<svg className="chevron" width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 7 5 5 5-5" /></svg>
          </summary>
          <div className="profile-options"><button type="button" onClick={() => { if (profileMenu.current) profileMenu.current.open = false; setSettingsOpen(true) }}>Settings</button><button type="button" onClick={handleLogout} disabled={busy || asking}>Log out</button></div>
        </details>
      </div>
    </header>
    <dialog ref={settingsDialog} className="settings-dialog" aria-labelledby="settings-title" onClose={() => setSettingsOpen(false)}>
      <div className="dialog-heading"><h2 id="settings-title">Settings</h2><button type="button" className="drawer-close" onClick={() => setSettingsOpen(false)} aria-label="Close settings"><CloseIcon /></button></div>
      <p className="settings-description">Your demo account details are managed by the local dataset.</p>
      <dl className="settings-facts"><div><dt>Name</dt><dd>{auth.user.full_name}</dd></div><div><dt>Email</dt><dd>{auth.user.email}</dd></div><div><dt>Company</dt><dd>{auth.user.company}</dd></div><div><dt>Role</dt><dd>{auth.user.role}</dd></div></dl>
      <DashboardKpiSettings
        open={settingsOpen}
        csrfToken={auth.csrf_token}
        onSaved={() => setDashboardRefreshKey((current) => current + 1)}
        onSessionExpired={clearSession}
      />
    </dialog>
    <dialog ref={historyDialog} className="history-dialog" aria-labelledby="history-title" onClose={() => setHistoryOpen(false)}>
      <div className="dialog-heading"><div><h2 id="history-title">Chat history</h2><p>From this sign-in session</p></div><button type="button" className="drawer-close" onClick={() => setHistoryOpen(false)} aria-label="Close history"><CloseIcon /></button></div>
      <ul className="history-list">{chatSessions.map((session) => <li key={session.id}><button type="button" onClick={() => { setActiveChatId(session.id); setQuestion(''); setHistoryOpen(false); changeChatView(true) }}><strong>{session.title}</strong><span>{historyDate.format(session.createdAt)}</span></button></li>)}</ul>
    </dialog>
    <main className="home-content">
      {error && <div className="error-banner" role="alert">{error}</div>}
      <section className={`conversation-stage ${chatOpen ? 'conversation-stage--open' : ''}`} aria-label={chatOpen ? 'Sales conversation' : 'Ask about sales'}>
        {chatOpen && <svg className="conversation-outline" aria-hidden="true"><rect x="0" y="0" width="100%" height="100%" rx="28" /></svg>}
        {chatOpen ? <div className="chat-panel">
          <div className="chat-heading"><div><p className="chat-kicker">SOLVIGO ASSISTANT</p><h1>Your sales conversation</h1></div><button className="new-chat" type="button" disabled={asking} onClick={() => { setActiveChatId(null); setQuestion(''); changeChatView(false) }}><svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M10 3v14M3 10h14" /></svg>New chat</button></div>
          <div className="chat-messages" role="log" aria-live="polite" ref={chatMessagesRef}>{activeChat?.messages.map((entry) => <div key={entry.id} className={`chat-message chat-message--${entry.role}`}>
            {entry.role === 'user' ? <p>{entry.text}</p> : entry.response ? <AssistantMessage response={entry.response} /> : <p>{entry.text}</p>}
          </div>)}
            {asking && <div className="chat-message chat-message--assistant" role="status" aria-label="Checking your question"><span className="typing-dots"><i /><i /><i /></span></div>}
          </div>
          {activeChat?.error && <div className="chat-error" role="alert"><p>{activeChat.error}</p>{activeChat.errorStatus !== 422 && activeChat.errorStatus !== 403 && <button type="button" disabled={asking} onClick={() => void submitQuestion(activeChat.messages.at(-1)?.text ?? '')}>Retry question</button>}</div>}
        </div> : <div className="welcome-copy"><h1>Welcome back, {firstName}.</h1><p>Ask a question, explore your sales data or continue a conversation.</p><div className="suggested-questions" aria-label="Suggested questions"><span>Suggested for your role</span><div>{roleQuestions(auth.user.role).map((suggestion) => <button type="button" key={suggestion} disabled={asking} onClick={() => void submitQuestion(suggestion)}>{suggestion}</button>)}</div></div></div>}
        <QuestionComposer question={question} setQuestion={setQuestion} onSubmit={handleQuestion} asking={asking} composerRef={composerRef} />
        {chatOpen && <p className="chat-note">Chart and table follow-ups can reuse the previous result. Dashboard filters do not apply to Gemini questions.</p>}
        {!chatOpen && asking && <div className="hero-loading" role="status" aria-label="Checking your question"><span className="typing-dots"><i /><i /><i /></span></div>}
      </section>
      <Dashboard key={auth.user.user_id} onSessionExpired={clearSession} subdued={chatOpen} refreshKey={dashboardRefreshKey} />
    </main>
  </div>
}

export default App
