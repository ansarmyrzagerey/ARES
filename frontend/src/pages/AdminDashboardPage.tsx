import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getJson, postJson } from '../api'

type UserListItem = {
  id: number
  username: string
  email: string
  first_name: string
  date_joined: string | null
  account_state: string
  providers?: string[]
  role: string
  is_current?: boolean
}

type AdminUsersResponse = {
  users: UserListItem[]
}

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

type AdminUserDetail = {
  user: { name: string; username?: string }
  account_state: {
    state: string
    failed_attempts: number
    locked_until: string | null
  }
  known_ips: KnownIP[]
  risk_assessments: RiskAssessment[]
  state_changes: StateChange[]
}

const formatDate = (iso: string | null) => {
  if (!iso) return '—'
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

const ACCOUNT_STATES = ['active', 'locked', 'challenged', 'suspended'] as const
const SCORE_REFERENCE = 'Risk score ranges: <40 Allow, 40–74 Challenge, ≥75 Lock. Suspended is manual only.'

const AdminDashboardPage = () => {
  const navigate = useNavigate()
  const [users, setUsers] = useState<UserListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedUser, setSelectedUser] = useState<UserListItem | null>(null)
  const [userDetail, setUserDetail] = useState<AdminUserDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [changeState, setChangeState] = useState<string>('active')
  const [changeReason, setChangeReason] = useState('')
  const [changeStateSubmitting, setChangeStateSubmitting] = useState(false)
  const [changeStateError, setChangeStateError] = useState<string | null>(null)
  const [changeStateSuccess, setChangeStateSuccess] = useState(false)

  useEffect(() => {
    getJson<AdminUsersResponse>('/auth/admin/users/')
      .then((data) => setUsers(data.users))
      .catch((e) => {
        const msg = e instanceof Error ? e.message : 'Request failed'
        if (msg.includes('401')) {
          window.sessionStorage.removeItem('auth_user_role')
          navigate('/login')
          return
        }
        if (msg.includes('403')) {
          navigate('/dashboard')
          return
        }
        setError(msg)
        setUsers([])
      })
      .finally(() => setLoading(false))
  }, [navigate])

  const handleUserClick = useCallback((u: UserListItem) => {
    setSelectedUser(u)
    setUserDetail(null)
    setDetailError(null)
    setChangeState(u.account_state)
    setChangeReason('')
    setChangeStateError(null)
    setChangeStateSuccess(false)
    setDetailLoading(true)
    getJson<AdminUserDetail>(`/auth/admin/users/${u.id}/`)
      .then((d) => {
        setUserDetail(d)
        setChangeState(d.account_state.state)
      })
      .catch((e) => setDetailError(e instanceof Error ? e.message : 'Failed to load user details'))
      .finally(() => setDetailLoading(false))
  }, [])

  const closeUserMenu = useCallback(() => {
    setSelectedUser(null)
    setUserDetail(null)
    setDetailError(null)
    setChangeStateError(null)
    setChangeStateSuccess(false)
  }, [])

  const refetchUserDetail = useCallback(() => {
    if (!selectedUser) return
    getJson<AdminUserDetail>(`/auth/admin/users/${selectedUser.id}/`)
      .then((d) => {
        setUserDetail(d)
        setChangeState(d.account_state.state)
      })
      .catch(() => {})
  }, [selectedUser])

  const handleChangeStateSubmit = useCallback(async () => {
    if (!selectedUser) return
    setChangeStateSubmitting(true)
    setChangeStateError(null)
    setChangeStateSuccess(false)
    try {
      await postJson<{ status: string; account_state: AdminUserDetail['account_state']; state_changes: StateChange[] }>(
        `/auth/admin/users/${selectedUser.id}/change-state/`,
        { state: changeState, reason: changeReason || 'Admin change' },
      )
      setChangeStateSuccess(true)
      refetchUserDetail()
      getJson<AdminUsersResponse>('/auth/admin/users/').then((data) => setUsers(data.users))
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Failed to change status'
      setChangeStateError(msg)
    } finally {
      setChangeStateSubmitting(false)
    }
  }, [selectedUser, changeState, changeReason, refetchUserDetail])

  const handleLogout = async () => {
    try {
      await postJson<{ status: string }>('/auth/logout/', {})
    } finally {
      window.sessionStorage.removeItem('auth_user_name')
      window.sessionStorage.removeItem('auth_user_role')
      navigate('/login')
    }
  }

  const userName = window.sessionStorage.getItem('auth_user_name') ?? 'Admin'
  const initials = userName
    .split(/\s+/)
    .map((s) => s[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)

  if (loading) {
    return (
      <div className="dashboard-page admin-dashboard-page" id="admin-dashboard-page">
        <header className="dashboard-header">
          <div className="dashboard-brand">
            <span className="dashboard-logo" aria-hidden="true">ARES</span>
            <span className="dashboard-tagline">Admin</span>
          </div>
          <button type="button" className="dashboard-logout-btn" onClick={handleLogout}>
            Logout
          </button>
        </header>
        <main className="dashboard-main">
          <p className="dashboard-loading">Loading…</p>
        </main>
      </div>
    )
  }

  if (error) {
    return (
      <div className="dashboard-page admin-dashboard-page" id="admin-dashboard-page">
        <header className="dashboard-header">
          <div className="dashboard-brand">
            <span className="dashboard-logo" aria-hidden="true">ARES</span>
            <span className="dashboard-tagline">Admin</span>
          </div>
          <button type="button" className="dashboard-logout-btn" onClick={handleLogout}>
            Logout
          </button>
        </header>
        <main className="dashboard-main">
          <p className="dashboard-error">{error}</p>
        </main>
      </div>
    )
  }

  return (
    <div className="dashboard-page admin-dashboard-page" id="admin-dashboard-page">
      <header className="dashboard-header">
        <div className="dashboard-brand">
          <span className="dashboard-logo" aria-hidden="true">ARES</span>
          <span className="dashboard-tagline">Admin</span>
        </div>
        <div className="dashboard-header-actions">
          <span className="dashboard-user-badge">
            <span className="dashboard-avatar" aria-hidden="true">{initials}</span>
            <span className="dashboard-user-name">{userName}</span>
          </span>
          <button type="button" className="dashboard-logout-btn" onClick={handleLogout}>
            Logout
          </button>
        </div>
      </header>

      <main className="dashboard-main">
        <section className="dashboard-hero">
          <h1 className="dashboard-hero-title">All users</h1>
          <p className="dashboard-hero-subtitle">
            {users.length} user{users.length !== 1 ? 's' : ''} in the system.
          </p>
        </section>

        <section className="dashboard-card dashboard-card-wide">
          <h2 className="dashboard-card-title">User list</h2>
          {users.length === 0 ? (
            <p className="dashboard-empty">No users yet.</p>
          ) : (
            <div className="admin-users-table-wrap">
              <table className="admin-users-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Username</th>
                    <th>Email</th>
                    <th>Name</th>
                    <th>Type</th>
                    <th>Providers</th>
                    <th>Account state</th>
                    <th>Date joined</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => {
                    const isSelf = u.is_current === true
                    return (
                      <tr
                        key={u.id}
                        className={`admin-user-row${isSelf ? ' admin-user-row-self' : ''}`}
                        onClick={isSelf ? undefined : () => handleUserClick(u)}
                        role={isSelf ? undefined : 'button'}
                        tabIndex={isSelf ? -1 : 0}
                        onKeyDown={
                          isSelf
                            ? undefined
                            : (e) => {
                                if (e.key === 'Enter' || e.key === ' ') {
                                  e.preventDefault()
                                  handleUserClick(u)
                                }
                              }
                        }
                      >
                        <td>{u.id}</td>
                        <td>
                          <code className="dashboard-ip">
                            {u.username}
                            {isSelf && <span className="admin-user-self-label"> (you · read-only)</span>}
                          </code>
                        </td>
                        <td>{u.email || '—'}</td>
                        <td>{u.first_name || '—'}</td>
                        <td className="admin-user-role-cell">
                          {u.role === 'admin' ? 'Admin' : 'User'}
                        </td>
                        <td>
                          {u.providers && u.providers.length > 0 ? (
                            <div className="admin-user-providers">
                              {u.providers.map((p) => (
                                <span
                                  key={p}
                                  className={`admin-user-provider-badge admin-user-provider-${p}`}
                                >
                                  {p === 'google' ? 'Google' : p === 'facebook' ? 'Facebook' : p}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <span className="admin-user-provider-none">Password only</span>
                          )}
                        </td>
                        <td>
                          <span className={`dashboard-state-badge dashboard-state-${u.account_state}`}>
                            {u.account_state}
                          </span>
                        </td>
                        <td>{formatDate(u.date_joined)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>

      {selectedUser && (
        <div className="admin-user-menu-overlay" onClick={closeUserMenu} aria-hidden="false">
          <div
            className="admin-user-menu"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-labelledby="admin-user-menu-title"
            aria-modal="true"
          >
            <header className="admin-user-menu-header">
              <h2 id="admin-user-menu-title" className="admin-user-menu-title">
                {selectedUser.first_name || selectedUser.username}
              </h2>
              <button
                type="button"
                className="admin-user-menu-close"
                onClick={closeUserMenu}
                aria-label="Close"
              >
                ×
              </button>
            </header>
            <div className="admin-user-menu-body">
              {detailLoading && <p className="dashboard-loading">Loading…</p>}
              {detailError && <p className="dashboard-error">{detailError}</p>}
              {userDetail && !detailLoading && (
                <div className="admin-user-menu-content">
                  <section className="dashboard-card">
                    <h3 className="dashboard-card-title">Account state</h3>
                    <p className="dashboard-card-desc">Current status and failed attempts</p>
                    <p>
                      <strong className={`dashboard-state-badge dashboard-state-${userDetail.account_state.state}`}>
                        {userDetail.account_state.state}
                      </strong>
                      {userDetail.account_state.failed_attempts > 0 && (
                        <> · {userDetail.account_state.failed_attempts} failed login{userDetail.account_state.failed_attempts !== 1 ? 's' : ''}</>
                      )}
                      {userDetail.account_state.locked_until && (
                        <> · Locked until {formatDate(userDetail.account_state.locked_until)}</>
                      )}
                    </p>
                  </section>
                  <section className="dashboard-card">
                    <h3 className="dashboard-card-title">Change account status</h3>
                    <p className="dashboard-card-desc">{SCORE_REFERENCE}</p>
                    <div className="admin-change-state-form">
                      <label htmlFor="admin-state-select" className="admin-change-state-label">
                        New status
                      </label>
                      <select
                        id="admin-state-select"
                        className="admin-change-state-select"
                        value={changeState}
                        onChange={(e) => setChangeState(e.target.value)}
                        disabled={changeStateSubmitting}
                      >
                        {ACCOUNT_STATES.map((s) => (
                          <option key={s} value={s}>{s}</option>
                        ))}
                      </select>
                      <label htmlFor="admin-state-reason" className="admin-change-state-label">
                        Reason (optional)
                      </label>
                      <input
                        id="admin-state-reason"
                        type="text"
                        className="admin-change-state-input"
                        placeholder="e.g. Admin change"
                        value={changeReason}
                        onChange={(e) => setChangeReason(e.target.value)}
                        disabled={changeStateSubmitting}
                      />
                      {changeStateError && (
                        <p className="dashboard-error admin-change-state-error">{changeStateError}</p>
                      )}
                      {changeStateSuccess && (
                        <p className="admin-change-state-success">Status updated.</p>
                      )}
                      <button
                        type="button"
                        className="dashboard-btn admin-change-state-btn"
                        onClick={handleChangeStateSubmit}
                        disabled={changeStateSubmitting || changeState === userDetail.account_state.state}
                      >
                        {changeStateSubmitting ? 'Updating…' : 'Update status'}
                      </button>
                    </div>
                  </section>
                  <section className="dashboard-card">
                    <h3 className="dashboard-card-title">Registered IPs</h3>
                    <p className="dashboard-card-desc">IPs used for successful logins</p>
                    {userDetail.known_ips.length === 0 ? (
                      <p className="dashboard-empty">No IPs recorded.</p>
                    ) : (
                      <ul className="dashboard-list">
                        {userDetail.known_ips.map((ip) => (
                          <li key={ip.ip_address} className="dashboard-list-item">
                            <code className="dashboard-ip">{ip.ip_address}</code>
                            <span className="dashboard-meta">First seen {formatDate(ip.first_seen)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                  <section className="dashboard-card">
                    <h3 className="dashboard-card-title">Risk assessments</h3>
                    <p className="dashboard-card-desc">Score, factors, decision</p>
                    {userDetail.risk_assessments.length === 0 ? (
                      <p className="dashboard-empty">No risk assessments yet.</p>
                    ) : (
                      <ul className="dashboard-list">
                        {userDetail.risk_assessments.map((r, i) => (
                          <li key={i} className="dashboard-list-item dashboard-risk-item">
                            <span className="dashboard-risk-score">Score {r.score}</span>
                            <span className="dashboard-risk-decision">{r.decision}</span>
                            {r.llm_used && <span className="dashboard-meta">LLM</span>}
                            <span className="dashboard-meta">{formatFactors(r.factors_json)}</span>
                            <span className="dashboard-meta">{formatDate(r.created_at)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                  <section className="dashboard-card">
                    <h3 className="dashboard-card-title">State changes</h3>
                    <p className="dashboard-card-desc">Recent transitions</p>
                    {userDetail.state_changes.length === 0 ? (
                      <p className="dashboard-empty">No state changes yet.</p>
                    ) : (
                      <ul className="dashboard-list">
                        {userDetail.state_changes.map((s, i) => (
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
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default AdminDashboardPage
