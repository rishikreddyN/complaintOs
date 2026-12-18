const tones = {
  connected: 'success', saved: 'success', retained: 'success', successful: 'success', resolved: 'success', confirmed: 'success',
  open: 'accent', investigating: 'accent', temporary: 'warning', pending: 'warning', failed: 'danger', rejected: 'danger',
  disconnected: 'danger', unavailable: 'danger', error: 'danger', unverified: 'muted', inconclusive: 'muted',
}

export function StatusPill({ value }) {
  const tone = tones[String(value).toLowerCase()] || 'muted'
  return <span className={`status-pill status-${tone}`}><i />{String(value).replaceAll('_', ' ')}</span>
}

export function Eyebrow({ children }) { return <div className="eyebrow">{children}</div> }

export function EmptyState({ title = 'No records yet', body = 'Connect the backend or create a record to see it here.' }) {
  return <div className="empty-state"><span className="empty-mark">∅</span><strong>{title}</strong><p>{body}</p></div>
}

export function ErrorState({ message }) {
  const storageIssue = message && /storage|permission|supabase|database/i.test(message)
  return <div className="error-state"><strong>{storageIssue ? 'Data source unavailable' : 'Backend unavailable'}</strong><p>{message || 'Start the ComplaintOS API to load live records.'}</p></div>
}

export function LoadingLine() { return <div className="loading-line" aria-label="Loading" /> }
