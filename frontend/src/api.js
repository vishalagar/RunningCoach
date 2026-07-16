// Single fetch wrapper for the PaceCoach API. Every helper returns parsed JSON
// or throws an Error whose message is safe to show the runner.

export async function api(path, options = {}) {
  const isFormData = options.body instanceof FormData
  const response = await fetch(path, {
    credentials: 'include',
    ...options,
    headers: isFormData
      ? options.headers || {}
      : { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })
  if (response.status === 204) return null
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = typeof payload.detail === 'string' ? payload.detail : 'Something went wrong. Please try again.'
    throw new Error(detail)
  }
  return payload
}

export const login = (email, name) => api('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, name }) })
export const logout = () => api('/api/auth/logout', { method: 'POST' })
export const fetchMe = () => api('/api/auth/me')
export const updateProfile = (changes) => api('/api/users/me', { method: 'PATCH', body: JSON.stringify(changes) })

export const createGoal = (goal) => api('/api/goals', { method: 'POST', body: JSON.stringify(goal) })
export const fetchActiveGoal = () => api('/api/goals/active')

export const fetchRuns = (daysBack = 90) => api(`/api/runs?days_back=${daysBack}`)
export const createRun = (run) => api('/api/runs', { method: 'POST', body: JSON.stringify(run) })

export const fetchActivePlan = () => api('/api/plan/active')
export const fetchPlanHistory = () => api('/api/plan/history')
export const fetchPredictions = () => api('/api/predictions')
export const fetchNotes = (limit = 20) => api(`/api/coach/notes?limit=${limit}`)
export const coachCheckin = () => api('/api/coach/checkin', { method: 'POST' })
export const sendChat = (message) => api('/api/coach/chat', { method: 'POST', body: JSON.stringify({ message }) })
export const fetchChat = (limit = 50) => api(`/api/coach/chat?limit=${limit}`)

export function uploadScreenshots(files) {
  const form = new FormData()
  files.forEach((file) => form.append('images', file))
  return api('/api/imports', { method: 'POST', body: form })
}

export const confirmImport = (importId, runs) =>
  api(`/api/imports/${importId}/confirm`, { method: 'POST', body: JSON.stringify({ runs }) })
