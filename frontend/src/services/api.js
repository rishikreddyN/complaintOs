const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

function formatErrorDetail(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map(item => {
      if (typeof item === 'string') return item
      const location = Array.isArray(item?.loc) ? item.loc.filter(part => part !== 'body').join('.') : ''
      return location ? `${location}: ${item.msg || 'Invalid value'}` : (item?.msg || 'Request validation failed')
    }).join(' · ')
  }
  if (detail && typeof detail === 'object') return detail.message || detail.msg || JSON.stringify(detail)
  return ''
}

function normalizeObjectPayload(payload, label) {
  let normalized = payload
  if (typeof normalized === 'string') {
    try {
      normalized = JSON.parse(normalized)
    } catch {
      throw new Error(`${label} must be valid JSON`)
    }
  }
  if (!normalized || Array.isArray(normalized) || typeof normalized !== 'object') {
    throw new Error(`${label} must be an object`)
  }
  return normalized
}

async function request(path, options = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(formatErrorDetail(body.detail) || `Request failed (${response.status})`)
  return body
}

export const api = {
  getComplaints: (params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== '' && value != null))
    return request(`/complaints?${query}`)
  },
  getComplaint: (id) => request(`/complaints/${id}`),
  submitComplaint: (payload, key) => request('/complaints', { method: 'POST', headers: key ? { 'Idempotency-Key': key } : {}, body: JSON.stringify(normalizeObjectPayload(payload, 'Complaint payload')) }),
  analyzeComplaint: (id) => request(`/intelligence/analyze/${id}`, { method: 'POST' }),
  getPatterns: () => request('/intelligence/patterns'),
  getInsights: () => request('/intelligence/insights'),
  createInvestigation: (payload, key) => request('/investigations', { method: 'POST', headers: key ? { 'Idempotency-Key': key } : {}, body: JSON.stringify(payload) }),
  updateInvestigation: (id, payload) => request(`/investigations/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  getInvestigations: (id) => request(`/complaints/${id}/investigations`),
  createResolution: (payload, key) => request('/resolutions', { method: 'POST', headers: key ? { 'Idempotency-Key': key } : {}, body: JSON.stringify(payload) }),
  getResolutions: (id) => request(`/complaints/${id}/resolutions`),
}

export { API_URL }
