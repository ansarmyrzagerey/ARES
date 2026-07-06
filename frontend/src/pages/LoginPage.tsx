import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import type { FormEvent } from 'react'
import { postJson, API_BASE, type LoginResponse } from '../api'
import { isValidIdentifier } from '../validation'

const LoginPage = () => {
  const [showPassword, setShowPassword] = useState(false)
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [challengedIdentifier, setChallengedIdentifier] = useState<string | null>(null)
  const [verificationCode, setVerificationCode] = useState('')
  const [isVerifying, setIsVerifying] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    // If an OAuth login triggered a CHALLENGED decision, the callback page
    // stores the identifier here so we can immediately show the verification view.
    try {
      const oauthIdentifier = window.sessionStorage.getItem('oauth_challenged_identifier')
      if (oauthIdentifier) {
        setChallengedIdentifier(oauthIdentifier)
        window.sessionStorage.removeItem('oauth_challenged_identifier')
      }
    } catch {
      // ignore storage errors
    }
  }, [])

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (challengedIdentifier) {
      handleVerify()
      return
    }
    if (isSubmitting) return

    setError(null)

    if (!isValidIdentifier(identifier)) {
      setError('Please enter a valid email or phone number.')
      return
    }
    setIsSubmitting(true)
    try {
      sessionStorage.removeItem('account_lock_state')
    } catch { /* ignore */ }

    try {
      const result = await postJson<LoginResponse>('/auth/login/', {
        identifier,
        password,
      })

      if (result.status === 'ok') {
        if (result.user?.name) {
          window.sessionStorage.setItem('auth_user_name', result.user.name)
        }
        if (result.role === 'admin') {
          window.sessionStorage.setItem('auth_user_role', 'admin')
          navigate('/admin/dashboard')
        } else {
          window.sessionStorage.setItem('auth_user_role', 'user')
          navigate('/dashboard')
        }
      } else {
        setError('Unable to sign you in right now.')
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Invalid credentials or network error.'
      const accountAction = err instanceof Error && (err as Error & { accountAction?: string }).accountAction
      const errIdentifier = err instanceof Error && (err as Error & { identifier?: string }).identifier
      const lockedUntil = err instanceof Error && (err as Error & { lockedUntil?: string }).lockedUntil
      setError(msg)
      if (accountAction === 'challenged') {
        setChallengedIdentifier(errIdentifier || identifier || null)
      } else if (accountAction === 'locked' || accountAction === 'suspended') {
        const lockState = { lockedUntil, accountAction }
        try {
          sessionStorage.setItem('account_lock_state', JSON.stringify(lockState))
        } catch { /* ignore */ }
        navigate('/account-locked', { state: lockState })
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleVerify = async () => {
    if (!challengedIdentifier || isVerifying) return
    setError(null)
    setIsVerifying(true)
    try {
      const result = await postJson<LoginResponse & { logged_in?: boolean }>('/auth/verify-challenge/', {
        identifier: challengedIdentifier,
        code: verificationCode,
      })
      if (result.status === 'ok') {
        if (result.user?.name) {
          window.sessionStorage.setItem('auth_user_name', result.user.name)
        }
        if (result.role === 'admin') {
          window.sessionStorage.setItem('auth_user_role', 'admin')
          navigate('/admin/dashboard')
        } else {
          window.sessionStorage.setItem('auth_user_role', 'user')
          navigate('/dashboard')
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Verification failed.')
    } finally {
      setIsVerifying(false)
    }
  }

  return (
    <div className="auth-page login-page" id="login-page">
      <div className="auth-card">
        <header className="auth-header">
          <h1 className="auth-title">Welcome back</h1>
          <p className="auth-subtitle">
            Log in to manage your activity in ARES.
          </p>
        </header>

        <form
          className="auth-form"
          id="login-form"
          onSubmit={handleSubmit}
          noValidate
        >
          {!challengedIdentifier ? (
            <>
              <div className="form-group">
                <label htmlFor="login-identifier" className="form-label">
                  Email or phone
                </label>
                <input
                  id="login-identifier"
                  className="auth-input login-input identifier-input"
                  type="text"
                  name="identifier"
                  placeholder="you@example.com"
                  autoComplete="username"
                  value={identifier}
                  onChange={(event) => setIdentifier(event.target.value)}
                />
              </div>

              <div className="form-group">
                <div className="form-label-row">
                  <label htmlFor="login-password" className="form-label">
                    Password
                  </label>
                  <button
                    type="button"
                    id="login-password-toggle"
                    className="link-button password-toggle"
                    onClick={() => setShowPassword((prev) => !prev)}
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                <div className="password-input-wrapper">
                  <input
                    id="login-password"
                    className="auth-input login-input password-input"
                    type={showPassword ? 'text' : 'password'}
                    name="password"
                    placeholder="Enter your password"
                    autoComplete="current-password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                  />
                </div>
              </div>

              <div className="form-footer-row">
                <Link
                  to="/forgot-password"
                  id="login-forgot-link"
                  className="link-button"
                >
                  Forgot password?
                </Link>
              </div>

              <button
                type="submit"
                id="login-submit-btn"
                className="primary-btn auth-btn"
                disabled={isSubmitting}
              >
                {isSubmitting ? 'Logging in…' : 'Login'}
              </button>

              {error && (
                <p
                  id="login-error-message"
                  className="status-hint"
                  style={{ marginTop: '0.75rem', textAlign: 'left', color: '#b91c1c' }}
                >
                  {error}
                </p>
              )}

              <div className="divider">
                <span>or continue with</span>
              </div>

              <div className="oauth-buttons">
                <button
                  type="button"
                  id="login-google-btn"
                  className="oauth-btn google-btn"
                  onClick={async () => {
                    try {
                      const res = await fetch(`${API_BASE}/auth/oauth/google/start/`, { credentials: 'include' })
                      const data = await res.json()
                      if (data.redirect_url) window.location.href = data.redirect_url
                    } catch { setError('Failed to start Google sign-in.') }
                  }}
                >
                  <span className="oauth-icon google-icon" aria-hidden="true">
                    G
                  </span>
                  <span>Login with Google</span>
                </button>
                <button
                  type="button"
                  id="login-facebook-btn"
                  className="oauth-btn facebook-btn"
                  onClick={async () => {
                    try {
                      const res = await fetch(`${API_BASE}/auth/oauth/facebook/start/`, { credentials: 'include' })
                      const data = await res.json()
                      if (data.redirect_url) window.location.href = data.redirect_url
                    } catch { setError('Failed to start Facebook sign-in.') }
                  }}
                >
                  <span className="oauth-icon facebook-icon" aria-hidden="true">
                    f
                  </span>
                  <span>Login with Facebook</span>
                </button>
              </div>
            </>
          ) : (
            <div className="verification-flow" style={{ marginTop: '0.5rem' }}>
              <p className="status-hint" style={{ marginBottom: '1rem', color: 'inherit' }}>
                Enter the 6-digit code we sent to <strong>{challengedIdentifier}</strong> to prove you own this account.
              </p>
              <div className="form-group">
                <label htmlFor="login-verification-code" className="form-label">
                  Verification code
                </label>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'flex-end' }}>
                  <input
                    id="login-verification-code"
                    className="auth-input login-input"
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]*"
                    maxLength={6}
                    placeholder="Enter 6-digit code"
                    autoComplete="one-time-code"
                    value={verificationCode}
                    onChange={(e) => setVerificationCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    style={{ flex: '1 1 8rem', minWidth: 0 }}
                  />
                  <button
                    type="button"
                    id="login-verify-btn"
                    className="primary-btn auth-btn"
                    disabled={isVerifying || verificationCode.length !== 6}
                    onClick={() => handleVerify()}
                  >
                    {isVerifying ? 'Verifying…' : 'Verify & log in'}
                  </button>
                </div>
              </div>
              {error && (
                <p className="status-hint" style={{ marginTop: '0.5rem', color: '#b91c1c' }}>
                  {error}
                </p>
              )}
            </div>
          )}
        </form>

        <p className="auth-switch-text">
          Don't have an account yet?{' '}
          <Link
            to="/signup"
            id="login-to-signup-link"
            className="link-button"
          >
            Sign up
          </Link>
        </p>
      </div>

      <aside className="auth-hero-panel" aria-hidden="true">
        <div className="auth-hero-content">
          <p className="auth-hero-kicker">Adaptive risk-based security</p>
          <h2 className="auth-hero-title">
            Keep sessions safe without slowing users down.
          </h2>
          <p className="auth-hero-body">
            Your authentication layer continuously monitors behavior and
            context, prompting for extra verification only when it really
            matters.
          </p>
          <div className="auth-hero-metadata">
            <div className="auth-hero-metadata-item">
              <span className="auth-hero-tag-dot" />
              <span>LLM-assisted anomaly detection</span>
            </div>
            <div className="auth-hero-metadata-item">
              <span>Self-healing Selenium locators</span>
            </div>
          </div>
        </div>
      </aside>
    </div>
  )
}

export default LoginPage
