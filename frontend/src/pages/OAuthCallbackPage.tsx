import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams, Link } from 'react-router-dom'
import { postJson, type LoginResponse } from '../api'

const OAuthCallbackPage = () => {
    const [searchParams] = useSearchParams()
    const navigate = useNavigate()
    const [error, setError] = useState<string | null>(null)
    const [processing, setProcessing] = useState(true)
    const hasRunRef = useRef(false)

    useEffect(() => {
        // In React StrictMode, effects run twice in development; guard to avoid
        // sending the OAuth code to our backend more than once.
        if (hasRunRef.current) return
        hasRunRef.current = true

        const provider = searchParams.get('provider') || ''
        const code = searchParams.get('code') || ''
        const state = searchParams.get('state') || ''

        const exchangeToken = async () => {
            if (!provider || !code || !state) {
                setError('Missing OAuth parameters. Please try logging in again.')
                setProcessing(false)
                return
            }
            try {
                const result = await postJson<LoginResponse & { provider?: string; token_masked?: string }>(
                    `/auth/oauth/${provider}/callback/`,
                    { code, state }
                )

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
                    setError('OAuth sign-in failed. Please try again.')
                    setProcessing(false)
                }
            } catch (err) {
                const msg = err instanceof Error ? err.message : 'OAuth failed.'
                const accountAction = err instanceof Error && (err as Error & { accountAction?: string }).accountAction
                const lockedUntil = err instanceof Error && (err as Error & { lockedUntil?: string }).lockedUntil
                const identifier = err instanceof Error && (err as Error & { identifier?: string }).identifier

                if (accountAction === 'locked' || accountAction === 'suspended') {
                    const lockState = { lockedUntil, accountAction }
                    try {
                        sessionStorage.setItem('account_lock_state', JSON.stringify(lockState))
                    } catch { /* ignore */ }
                    navigate('/account-locked', { state: lockState })
                    return
                }

                if (accountAction === 'challenged') {
                    // Reuse the existing challenged login flow on the password login page.
                    // Pass the identifier through sessionStorage so LoginPage can start
                    // directly in "enter verification code" mode.
                    try {
                        if (identifier) {
                            sessionStorage.setItem('oauth_challenged_identifier', identifier)
                        }
                    } catch { /* ignore */ }
                    navigate('/login')
                    return
                }

                setError(msg)
                setProcessing(false)
            }
        }

        exchangeToken()
    }, [searchParams, navigate])

    return (
        <div className="auth-page login-page" id="oauth-callback-page">
            <div className="auth-card" style={{ textAlign: 'center' }}>
                <header className="auth-header">
                    <h1 className="auth-title">
                        {processing ? 'Completing sign-in…' : 'Sign-in failed'}
                    </h1>
                </header>

                {processing && (
                    <p className="auth-subtitle" id="oauth-processing-text">
                        Exchanging authorization code with the provider. Please wait…
                    </p>
                )}

                {error && (
                    <div style={{ marginTop: '1.5rem' }}>
                        <p
                            id="oauth-error-message"
                            className="status-hint"
                            style={{ color: '#b91c1c', marginBottom: '1rem' }}
                        >
                            {error}
                        </p>
                        <Link to="/login" className="primary-btn auth-btn" style={{ display: 'inline-block', textDecoration: 'none' }}>
                            Return to login
                        </Link>
                    </div>
                )}
            </div>

            <aside className="auth-hero-panel" aria-hidden="true">
                <div className="auth-hero-content">
                    <p className="auth-hero-kicker">OAuth 2.0 Flow</p>
                    <h2 className="auth-hero-title">
                        Secure social authentication with risk interception.
                    </h2>
                    <p className="auth-hero-body">
                        Every OAuth login passes through the same risk scoring and fraud
                        analysis pipeline, ensuring consistent security regardless of
                        authentication method.
                    </p>
                </div>
            </aside>
        </div>
    )
}

export default OAuthCallbackPage
