import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { postJson } from '../api'
import { isValidIdentifier } from '../validation'

type PasswordResetResponse = {
  status: 'ok'
  message?: string
}

const ForgotPasswordPage = () => {
  const [step, setStep] = useState<'request' | 'confirm'>('request')
  const [identifier, setIdentifier] = useState('')
  const [code, setCode] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const navigate = useNavigate()

  const handleRequest = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (isSubmitting) return

    setError(null)
    setMessage(null)

    if (!identifier.trim()) {
      setError('Please enter your email or phone.')
      return
    }

    if (!isValidIdentifier(identifier)) {
      setError('Please enter a valid email or phone number.')
      return
    }

    setIsSubmitting(true)
    try {
      const result = await postJson<PasswordResetResponse>('/auth/password/forgot/', {
        identifier,
      })
      if (result.status === 'ok') {
        setMessage(
          result.message ||
            'If an account exists for this identifier, a password reset code has been sent.',
        )
        setStep('confirm')
      } else {
        setError('Unable to start password reset right now.')
      }
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : 'Password reset request failed or network error.'
      setError(msg)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleConfirm = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (isSubmitting) return

    setError(null)
    setMessage(null)

    if (!code.trim()) {
      setError('Please enter the password reset code.')
      return
    }
    if (!newPassword) {
      setError('Please enter a new password.')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setIsSubmitting(true)
    try {
      const result = await postJson<PasswordResetResponse>('/auth/password/reset/', {
        identifier,
        code,
        new_password: newPassword,
      })
      if (result.status === 'ok') {
        setMessage(
          result.message ||
            'Your password has been reset. You can now log in with your new password.',
        )
        // Give the user a short moment to read the message, then redirect.
        setTimeout(() => {
          navigate('/login')
        }, 1500)
      } else {
        setError('Unable to reset your password right now.')
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Password reset failed or network error.'
      setError(msg)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="auth-page forgot-password-page" id="forgot-password-page">
      <div className="auth-card">
        <header className="auth-header">
          <h1 className="auth-title">
            {step === 'request' ? 'Forgot your password?' : 'Check your email or phone'}
          </h1>
          <p className="auth-subtitle">
            {step === 'request'
              ? 'Enter your email or phone and we will send you a one-time code to reset your password.'
              : 'Enter the code you received and choose a new password to secure your account.'}
          </p>
        </header>

        {step === 'request' ? (
          <form
            className="auth-form"
            id="forgot-password-request-form"
            onSubmit={handleRequest}
            noValidate
          >
            <div className="form-group">
              <label htmlFor="forgot-password-identifier" className="form-label">
                Email or phone
              </label>
              <input
                id="forgot-password-identifier"
                className="auth-input forgot-password-input identifier-input"
                type="text"
                name="identifier"
                placeholder="you@example.com"
                autoComplete="email"
                value={identifier}
                onChange={(event) => setIdentifier(event.target.value)}
              />
            </div>

            <button
              type="submit"
              id="forgot-password-request-btn"
              className="primary-btn auth-btn"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Sending code…' : 'Send reset code'}
            </button>

            {error && (
              <p
                id="forgot-password-error-message"
                className="status-hint"
                style={{ marginTop: '0.75rem', textAlign: 'left', color: '#b91c1c' }}
              >
                {error}
              </p>
            )}
            {message && !error && (
              <p
                id="forgot-password-info-message"
                className="status-hint"
                style={{ marginTop: '0.75rem', textAlign: 'left' }}
              >
                {message}
              </p>
            )}

            <p className="auth-switch-text" style={{ marginTop: '1.5rem' }}>
              Remembered your password?{' '}
              <Link to="/login" id="forgot-password-back-to-login-link" className="link-button">
                Back to login
              </Link>
            </p>
          </form>
        ) : (
          <form
            className="auth-form"
            id="forgot-password-confirm-form"
            onSubmit={handleConfirm}
            noValidate
          >
            <div className="form-group">
              <label htmlFor="forgot-password-code" className="form-label">
                Password reset code
              </label>
              <input
                id="forgot-password-code"
                className="auth-input forgot-password-input code-input"
                type="text"
                name="code"
                inputMode="numeric"
                pattern="[0-9]*"
                maxLength={6}
                placeholder="Enter 6-digit code"
                autoComplete="one-time-code"
                value={code}
                onChange={(event) =>
                  setCode(event.target.value.replace(/\D/g, '').slice(0, 6))
                }
              />
            </div>

            <div className="form-group">
              <label htmlFor="forgot-password-new" className="form-label">
                New password
              </label>
              <input
                id="forgot-password-new"
                className="auth-input forgot-password-input new-password-input"
                type="password"
                name="newPassword"
                autoComplete="new-password"
                placeholder="Choose a new password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
              />
            </div>

            <div className="form-group">
              <label htmlFor="forgot-password-confirm" className="form-label">
                Confirm new password
              </label>
              <input
                id="forgot-password-confirm"
                className="auth-input forgot-password-input confirm-password-input"
                type="password"
                name="confirmPassword"
                autoComplete="new-password"
                placeholder="Repeat your new password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
              />
            </div>

            <button
              type="submit"
              id="forgot-password-reset-btn"
              className="primary-btn auth-btn"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Resetting password…' : 'Reset password'}
            </button>

            {error && (
              <p
                id="forgot-password-error-message"
                className="status-hint"
                style={{ marginTop: '0.75rem', textAlign: 'left', color: '#b91c1c' }}
              >
                {error}
              </p>
            )}
            {message && !error && (
              <p
                id="forgot-password-info-message"
                className="status-hint"
                style={{ marginTop: '0.75rem', textAlign: 'left' }}
              >
                {message}
              </p>
            )}

            <p className="auth-switch-text" style={{ marginTop: '1.5rem' }}>
              Entered the wrong address?{' '}
              <button
                type="button"
                id="forgot-password-start-over-btn"
                className="link-button"
                onClick={() => {
                  setStep('request')
                  setCode('')
                  setNewPassword('')
                  setConfirmPassword('')
                  setError(null)
                  setMessage(null)
                }}
              >
                Start over
              </button>
            </p>
          </form>
        )}
      </div>

      <aside className="auth-hero-panel" aria-hidden="true">
        <div className="auth-hero-content">
          <p className="auth-hero-kicker">Account recovery</p>
          <h2 className="auth-hero-title">Recover access without weakening security.</h2>
          <p className="auth-hero-body">
            Password resets use one-time codes and still respect fraud-based account states,
            keeping attackers locked out while helping real users get back in.
          </p>
        </div>
      </aside>
    </div>
  )
}

export default ForgotPasswordPage

