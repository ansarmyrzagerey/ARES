const PHONE_RE = /^\+?[0-9]{7,15}$/

export const isValidIdentifier = (value: string): boolean => {
  const raw = (value || '').trim()
  if (!raw) return false

  // Email: must contain "@" and at least one "." after the "@"
  const atIndex = raw.indexOf('@')
  if (atIndex > 0) {
    const domain = raw.slice(atIndex + 1)
    if (domain.includes('.')) return true
  }

  // Phone: strip common formatting characters, then validate
  const cleaned = raw.replace(/[\s\-().]+/g, '')
  return PHONE_RE.test(cleaned)
}

