import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import type { FormEvent } from 'react'
import { postJson, API_BASE, type SignupResponse } from '../api'
import { isValidIdentifier } from '../validation'

type PasswordStrength = {
  score: number
  label: string
  colorClass: 'strength-weak' | 'strength-medium' | 'strength-strong'
}

const getPasswordStrength = (value: string): PasswordStrength => {
  if (!value) {
    return { score: 0, label: 'Weak', colorClass: 'strength-weak' }
  }

  let score = 0
  if (value.length >= 8) score += 1
  if (/[A-Z]/.test(value)) score += 1
  if (/[0-9]/.test(value)) score += 1
  if (/[^A-Za-z0-9]/.test(value)) score += 1

  if (score >= 3) {
    return { score, label: 'Strong', colorClass: 'strength-strong' }
  }

  if (score === 2) {
    return { score, label: 'Medium', colorClass: 'strength-medium' }
  }

  return { score, label: 'Weak', colorClass: 'strength-weak' }
}

const SignupPage = () => {
  const [fullName, setFullName] = useState('')
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const navigate = useNavigate()

  const strength = useMemo(() => getPasswordStrength(password), [password])
  const strengthWidth =
    strength.score <= 0 ? '0%' : `${Math.min(strength.score, 4) * 25}%`

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (isSubmitting) return

    setError(null)

    if (!fullName || !identifier || !password) {
      setError('Please fill in all required fields.')
      return
    }

    if (!isValidIdentifier(identifier)) {
      setError('Please enter a valid email or phone number.')
      return
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setIsSubmitting(true)

    try {
      const result = await postJson<SignupResponse>('/auth/signup/', {
        full_name: fullName,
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
        setError('Unable to create your account right now.')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign up failed or network error.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="auth-page signup-page" id="signup-page">
      <div className="auth-card">
        <header className="auth-header">
          <h1 className="auth-title">Sign up in seconds</h1>
          <p className="auth-subtitle">
            Start with email or phone, add additional verification factors when
            you&apos;re ready.
          </p>
        </header>

        <form
          className="auth-form"
          id="signup-form"
          onSubmit={handleSubmit}
          noValidate
        >
          <div className="form-group">
            <label htmlFor="signup-fullname-input" className="form-label">
              Full name
            </label>
            <input
              id="signup-fullname-input"
              className="auth-input signup-input fullname-input"
              type="text"
              name="fullName"
              placeholder="Jane Doe"
              autoComplete="name"
              value={fullName}
              onChange={(event) => setFullName(event.target.value)}
            />
          </div>

          <div className="form-group">
            <label htmlFor="signup-identifier-input" className="form-label">
              Email or phone
            </label>
            <input
              id="signup-identifier-input"
              className="auth-input signup-input identifier-input"
              type="text"
              name="identifier"
              placeholder="you@example.com"
              autoComplete="email"
              value={identifier}
              onChange={(event) => setIdentifier(event.target.value)}
            />
          </div>

          <div className="form-group">
            <div className="form-label-row">
              <label htmlFor="signup-password-input" className="form-label">
                Password
              </label>
            </div>
            <input
              id="signup-password-input"
              className="auth-input signup-input password-input"
              type="password"
              name="password"
              placeholder="Create a strong password"
              autoComplete="new-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <div
              className="password-strength"
              id="signup-password-strength-indicator"
            >
              <div className="strength-bar">
                <div
                  className={`strength-bar-fill ${strength.colorClass}`}
                  style={{ width: strengthWidth }}
                />
              </div>
              <span className="strength-label">{strength.label}</span>
            </div>
          </div>

          <div className="form-group">
            <label
              htmlFor="signup-confirm-password-input"
              className="form-label"
            >
              Confirm password
            </label>
            <input
              id="signup-confirm-password-input"
              className="auth-input signup-input confirm-password-input"
              type="password"
              name="confirmPassword"
              placeholder="Repeat your password"
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
            />
          </div>

          <button
            type="submit"
            id="signup-submit-btn"
            className="primary-btn auth-btn"
            disabled={isSubmitting}
          >
            {isSubmitting ? 'Creating account…' : 'Sign up'}
          </button>

          {error && (
            <p
              id="signup-error-message"
              className="status-hint"
              style={{ marginTop: '0.75rem', textAlign: 'left', color: '#b91c1c' }}
            >
              {error}
            </p>
          )}

          <div className="divider">
            <span>or sign up with</span>
          </div>

          <div className="oauth-buttons">
            <button
              type="button"
              id="signup-google-btn"
              className="oauth-btn google-btn"
              onClick={async () => {
                try {
                  const res = await fetch(`${API_BASE}/auth/oauth/google/start/`, { credentials: 'include' })
                  const data = await res.json()
                  if (data.redirect_url) window.location.href = data.redirect_url
                } catch { setError('Failed to start Google sign-up.') }
              }}
            >
              <span className="oauth-icon google-icon" aria-hidden="true">
                G
              </span>
              <span>Sign up with Google</span>
            </button>
            <button
              type="button"
              id="signup-facebook-btn"
              className="oauth-btn facebook-btn"
              onClick={async () => {
                try {
                  const res = await fetch(`${API_BASE}/auth/oauth/facebook/start/`, { credentials: 'include' })
                  const data = await res.json()
                  if (data.redirect_url) window.location.href = data.redirect_url
                } catch { setError('Failed to start Facebook sign-up.') }
              }}
            >
              <span className="oauth-icon facebook-icon" aria-hidden="true">
                f
              </span>
              <span>Sign up with Facebook</span>
            </button>
          </div>
        </form>

        <p className="auth-switch-text">
          Already have an account?{' '}
          <Link
            to="/login"
            id="signup-to-login-link"
            className="link-button"
          >
            Log in
          </Link>
        </p>
      </div>

      <aside className="auth-hero-panel" aria-hidden="true">
        <div className="auth-hero-content">
          <p className="auth-hero-kicker">Designed for testing</p>
          <h2 className="auth-hero-title">
            Stable locators for self-healing Selenium.
          </h2>
          <p className="auth-hero-body">
            Every input and action is tagged with clear IDs and class names,
            making automated tests resilient when the UI evolves.
          </p>
          <div className="auth-hero-metadata">
            <div className="auth-hero-metadata-item">
              <span className="auth-hero-tag-dot" />
              <span>Explicit IDs for critical flows</span>
            </div>
            <div className="auth-hero-metadata-item">
              <span>Semantic grouping for locators</span>
            </div>
          </div>
        </div>
      </aside>
    </div>
  )
}

export default SignupPage
