
const API_BASE = import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '')

export function getToken(): string | null {
  return localStorage.getItem('dg_token')
}
export function setToken(token: string) { localStorage.setItem('dg_token', token) }
export function clearToken() { localStorage.removeItem('dg_token') }

async function request<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...((opts.headers as Record<string,string>) || {}) }
  if (token) headers['Authorization'] = `Bearer ${token}`
  const res = await fetch(`${API_BASE}${path}`, { ...opts, headers })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  if (res.status === 204) return undefined as T
  return res.json()
}

export const api = {
  login: (email: string, password: string) => request<{access_token: string}>('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string, workspace_name: string) => request<{access_token: string}>('/api/auth/register', { method: 'POST', body: JSON.stringify({ email, password, workspace_name }) }),
  me: () => request<any>('/api/auth/me'),
  listModels: () => request<any[]>('/api/models'),
  getModel: (id: string) => request<any>(`/api/models/${id}`),
  createModel: (payload: any) => request<any>('/api/models', { method: 'POST', body: JSON.stringify(payload) }),
  updateModel: (id: string, payload: any) => request<any>(`/api/models/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  modelHealth: (id: string) => request<any>(`/api/models/${id}/health`),
  driftReports: (id: string) => request<any[]>(`/api/models/${id}/drift-reports?limit=100`),
  metrics: (id: string) => request<any[]>(`/api/models/${id}/metrics?limit=500`),
  recommendations: (id: string) => request<any[]>(`/api/models/${id}/recommendations?limit=20`),
  recentPredictions: (id: string) => request<any[]>(`/api/models/${id}/predictions/recent?limit=100`),
  triggerCheck: (id: string) => request<any>(`/api/models/${id}/check`, { method: 'POST' }),
  listRules: (modelId: string) => request<any[]>(`/api/alerts/models/${modelId}/rules`),
  createRule: (modelId: string, payload: any) => request<any>(`/api/alerts/models/${modelId}/rules`, { method: 'POST', body: JSON.stringify(payload) }),
  deleteRule: (ruleId: string) => request<any>(`/api/alerts/rules/${ruleId}`, { method: 'DELETE' }),
  listEvents: (modelId?: string) => request<any[]>(modelId ? `/api/alerts/events?model_id=${encodeURIComponent(modelId)}` : '/api/alerts/events'),
  resolveEvent: (id: string) => request<any>(`/api/alerts/events/${id}/resolve`, { method: 'POST' }),
}
