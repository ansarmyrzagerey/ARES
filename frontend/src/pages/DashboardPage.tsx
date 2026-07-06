import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getJson, postJson } from '../api'

type KnownIP = { ip_address: string; first_seen: string }
type RiskAssessment = {
  score: number
  factors_json: Record<string, unknown>
  decision: string
  reason: string
  llm_used: boolean
  created_at: string
}
type StateChange = {
  from_state: string
  to_state: string
  reason: string
  created_at: string
}

type DashboardData = {
  user: { name: string }
  account_state: {
    state: string
    failed_attempts: number
    locked_until: string | null
  }
  known_ips: KnownIP[]
  risk_assessments: RiskAssessment[]
  state_changes: StateChange[]
}

const formatDate = (iso: string) => {
  const d = new Date(iso)
  return d.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: d.getFullYear() !== new Date().getFullYear() ? 'numeric' : undefined,
    hour: '2-digit',
    minute: '2-digit',
  })
}

const formatFactors = (f: Record<string, unknown>) => {
  const parts: string[] = []
  if (f.new_ip) parts.push('New IP')
  if (typeof f.failed_attempts === 'number') parts.push(`${f.failed_attempts} failed attempts`)
  return parts.length ? parts.join(', ') : '—'
}

const DashboardPage = () => {
  const navigate = useNavigate()
  const [data, setData] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getJson<DashboardData>('/auth/dashboard/')
      .then(setData)
      .catch((e) => {
        if (e instanceof Error && e.message.includes('401')) {
          navigate('/login')
          return
        }
        setError(e instanceof Error ? e.message : 'Failed to load')
        setData(null)
      })
      .finally(() => setLoading(false))
  }, [navigate])

  const handleLogout = async () => {
    try {
      await postJson<{ status: string }>('/auth/logout/', {})
    } finally {
      window.sessionStorage.removeItem('auth_user_name')
      navigate('/login')
    }
  }

  const userName = data?.user?.name ?? window.sessionStorage.getItem('auth_user_name') ?? 'User'
  const initials = userName
    .split(/\s+/)
    .map((s) => s[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)

  if (loading) {
    return (
      <div className="dashboard-page" id="dashboard-page">
        <header className="dashboard-header">
          <div className="dashboard-brand">
            <span className="dashboard-logo" aria-hidden="true">ARES</span>
            <span className="dashboard-tagline">Secure portal</span>
          </div>
          <button type="button" id="dashboard-logout-btn" className="dashboard-logout-btn" onClick={handleLogout}>
            Logout
          </button>
        </header>
        <main className="dashboard-main">
          <p className="dashboard-loading">Loading…</p>
        </main>
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="dashboard-page" id="dashboard-page">
        <header className="dashboard-header">
          <div className="dashboard-brand">
            <span className="dashboard-logo" aria-hidden="true">ARES</span>
            <span className="dashboard-tagline">Secure portal</span>
          </div>
          <button type="button" id="dashboard-logout-btn" className="dashboard-logout-btn" onClick={handleLogout}>
            Logout
          </button>
        </header>
        <main className="dashboard-main">
          <p className="dashboard-error">{error ?? 'Unable to load dashboard.'}</p>
        </main>
      </div>
    )
  }

  const { account_state, known_ips, risk_assessments, state_changes } = data
  const visibleRiskAssessments = risk_assessments.filter((r) => r.decision !== 'ASSESS')

  return (
    <div className="dashboard-page" id="dashboard-page">
      <header className="dashboard-header">
        <div className="dashboard-brand">
          <span className="dashboard-logo" aria-hidden="true">ARES</span>
          <span className="dashboard-tagline">Secure portal</span>
        </div>
        <div className="dashboard-header-actions">
          <span className="dashboard-user-badge">
            <span className="dashboard-avatar" aria-hidden="true">{initials}</span>
            <span className="dashboard-user-name">{userName}</span>
          </span>
          <button
            type="button"
            id="dashboard-logout-btn"
            className="dashboard-logout-btn"
            onClick={handleLogout}
          >
            Logout
          </button>
        </div>
      </header>

      <main className="dashboard-main">
        <section className="dashboard-hero">
          <h1 className="dashboard-hero-title">
            Welcome back, <span className="dashboard-hero-name">{userName}</span>
          </h1>
          <p className="dashboard-hero-subtitle">
            Account status: <strong className={`dashboard-state-badge dashboard-state-${account_state.state}`}>
              {account_state.state}
            </strong>
            {account_state.failed_attempts > 0 && (
              <> · {account_state.failed_attempts} failed login{account_state.failed_attempts !== 1 ? 's' : ''}</>
            )}
          </p>
        </section>

        <div className="dashboard-grid">
          <section className="dashboard-card dashboard-card-ips">
            <h2 className="dashboard-card-title">Registered IPs</h2>
            <p className="dashboard-card-desc">IP addresses used for successful logins</p>
            {known_ips.length === 0 ? (
              <p className="dashboard-empty">No IPs recorded yet.</p>
            ) : (
              <ul className="dashboard-list">
                {known_ips.map((ip) => (
                  <li key={ip.ip_address} className="dashboard-list-item">
                    <code className="dashboard-ip">{ip.ip_address}</code>
                    <span className="dashboard-meta">First seen {formatDate(ip.first_seen)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="dashboard-card dashboard-card-risk">
            <h2 className="dashboard-card-title">Recent risk assessments</h2>
            <p className="dashboard-card-desc">Score, factors, and decision</p>
            {visibleRiskAssessments.length === 0 ? (
              <p className="dashboard-empty">No risk assessments yet.</p>
            ) : (
              <ul className="dashboard-list">
                {visibleRiskAssessments.map((r, i) => (
                  <li key={i} className="dashboard-list-item dashboard-risk-item">
                    <span className="dashboard-risk-score">Score {r.score}</span>
                    <span className="dashboard-risk-decision">{r.decision}</span>
                    <span className="dashboard-meta">{formatFactors(r.factors_json)}</span>
                    <span className="dashboard-meta">{formatDate(r.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="dashboard-card dashboard-card-wide dashboard-card-state">
            <h2 className="dashboard-card-title">Account state changes</h2>
            <p className="dashboard-card-desc">Recent transitions (Active, Locked, Challenged, Suspended)</p>
            {state_changes.length === 0 ? (
              <p className="dashboard-empty">No state changes yet.</p>
            ) : (
              <ul className="dashboard-list">
                {state_changes.map((s, i) => (
                  <li key={i} className="dashboard-list-item dashboard-state-item">
                    <span className="dashboard-state-transition">
                      <span className="dashboard-state-from">{s.from_state || '—'}</span>
                      <span className="dashboard-state-arrow">→</span>
                      <span className="dashboard-state-to">{s.to_state}</span>
                    </span>
                    <span className="dashboard-meta">{s.reason}</span>
                    <span className="dashboard-meta">{formatDate(s.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </main>
    </div>
  )
}

export default DashboardPage
