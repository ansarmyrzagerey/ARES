// Use same-origin requests; Vite dev server proxies to the backend.
export const API_BASE = ''

export type LoginResponse = {
  status: 'ok'
  user?: { name: string }
  role?: 'user' | 'admin'
}

export type SignupResponse = {
  status: 'ok'
  user: { name: string }
  role?: 'user' | 'admin'
}

export async function postJson<TResponse>(
  path: string,
  body: unknown,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    credentials: 'include',
    body: JSON.stringify(body),
  })

  if (!response.ok) {
    let msg = `Request failed (${response.status})`
    let accountAction: string | undefined
    let identifier: string | undefined
    let lockedUntil: string | undefined
    try {
      const d = await response.json() as {
        error?: string
        account_action?: string
        identifier?: string
        locked_until?: string
      }
      if (d?.error) msg = d.error
      accountAction = d?.account_action
      identifier = d?.identifier
      lockedUntil = d?.locked_until
    } catch {}
    const err = new Error(msg) as Error & { accountAction?: string; identifier?: string; lockedUntil?: string }
    err.accountAction = accountAction
    err.identifier = identifier
    err.lockedUntil = lockedUntil
    throw err
  }

  return (await response.json()) as TResponse
}

export async function getJson<TResponse>(path: string): Promise<TResponse> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: 'GET',
    credentials: 'include',
  })
  if (!response.ok) {
    throw new Error(`Request failed (${response.status})`)
  }
  return (await response.json()) as TResponse
}
