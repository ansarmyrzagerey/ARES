import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'

/** Format remaining seconds as MM:SS */
function formatCountdown(seconds: number): string {
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

const LOCK_STORAGE_KEY = 'account_lock_state'

const AccountLockedPage = () => {
  const { state } = useLocation() as { state?: { lockedUntil?: string; accountAction?: string } }
  const fromStorage = (() => {
    try {
      const raw = sessionStorage.getItem(LOCK_STORAGE_KEY)
      if (!raw) return null
      const parsed = JSON.parse(raw) as { lockedUntil?: string; accountAction?: string }
      return parsed
    } catch {
      return null
    }
  })()
  const lockedUntil = state?.lockedUntil ?? fromStorage?.lockedUntil
  const accountAction = (state?.accountAction ?? fromStorage?.accountAction) ?? 'locked'

  const getInitialSeconds = () => {
    if (!lockedUntil || accountAction !== 'locked') return null
    const until = new Date(lockedUntil).getTime()
    const now = Date.now()
    return Math.max(0, Math.floor((until - now) / 1000))
  }
  const [remainingSeconds, setRemainingSeconds] = useState<number | null>(getInitialSeconds)

  useEffect(() => {
    if (!lockedUntil || accountAction !== 'locked') return
    const compute = () => {
      const until = new Date(lockedUntil).getTime()
      const now = Date.now()
      const sec = Math.max(0, Math.floor((until - now) / 1000))
      setRemainingSeconds(sec)
      if (sec === 0) {
        try {
          sessionStorage.removeItem(LOCK_STORAGE_KEY)
        } catch {
          /* sessionStorage may be unavailable */
        }
      }
    }
    const interval = setInterval(compute, 1000)
    return () => clearInterval(interval)
  }, [lockedUntil, accountAction])

  const isLocked = accountAction === 'locked'
  const showCountdown = isLocked && remainingSeconds !== null

  return (
    <div
      className="status-page account-locked-page"
      id="account-locked-page"
    >
      <div className="status-card">
        <div className="status-icon warning-icon" aria-hidden="true">
          !
        </div>
        <h1 className="status-title">
          {isLocked ? 'Account temporarily locked' : 'Account suspended'}
        </h1>
        <p className="status-message">
          {isLocked
            ? showCountdown
              ? "For your security, we've temporarily locked this account after too many login attempts."
              : "For your security, we've temporarily locked this account after too many login attempts. Please try again later."
            : "Your account is currently suspended due to a security concern. It will not unlock automatically. Please contact an administrator to review and re-enable your account."}
        </p>

        {showCountdown && (
          <div className="status-extra">
            <span className="countdown-label">You can try again in</span>
            <div
              id="account-locked-countdown"
              className="countdown-placeholder"
            >
              {formatCountdown(remainingSeconds!)}
            </div>
          </div>
        )}

        <p className="status-hint">
          <Link
            to="/login"
            id="account-locked-back-to-login-link"
            className="link-button"
          >
            Return to login
          </Link>
        </p>
      </div>
    </div>
  )
}

export default AccountLockedPage
