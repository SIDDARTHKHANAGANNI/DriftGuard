import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api, clearToken } from '../api'

function badge(status?: string | null, score?: number | null) {
  const s = status || 'unknown'
  const color = s === 'healthy' ? 'bg-emerald-600/30 text-emerald-300 border-emerald-700' :
    s === 'warning' ? 'bg-amber-600/30 text-amber-300 border-amber-700' :
    s === 'critical' ? 'bg-rose-600/30 text-rose-300 border-rose-700' : 'bg-slate-700 text-slate-300 border-slate-600'
  return <span className={`inline-flex items-center gap-2 px-2 py-1 rounded border text-xs ${color}`}>
    <span className="font-medium uppercase">{s}</span>
    {score != null && <span>{score.toFixed(1)}</span>}
  </span>
}

export default function Models() {
  const qc = useQueryClient()
  const { data: models, isLoading, error } = useQuery({ queryKey: ['models'], queryFn: api.listModels })
  const [show, setShow] = useState(false)
  const [form, setForm] = useState({ name: '', version: '1', task_type: 'classification' })
  const [createdKey, setCreatedKey] = useState<string | null>(null)

  const create = useMutation({
    mutationFn: () => api.createModel({ ...form, feature_schema: {}, baseline_stats: {}, window_size: 200, check_interval_minutes: 5 }),
    onSuccess: (data) => { setCreatedKey(data.api_key); qc.invalidateQueries({ queryKey: ['models'] }); setShow(false) }
  })

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Models</h1>
          <p className="text-slate-400 text-sm">Register ML models, monitor drift, and track performance.</p>
        </div>
        <div className="flex gap-2">
          <Link to="/alerts" className="btn-secondary">Alert center</Link>
          <button className="btn" onClick={() => setShow(v=>!v)}>{show ? 'Cancel' : 'Register model'}</button>
          <button className="btn-secondary" onClick={() => { clearToken(); window.location.href='/login' }}>Logout</button>
        </div>
      </div>

      {createdKey && (
        <div className="card border-emerald-700 bg-emerald-950/30">
          <div className="font-medium text-emerald-300">Model created. Copy this API key now (shown once):</div>
          <code className="block mt-2 p-2 bg-slate-950 rounded text-emerald-200 break-all">{createdKey}</code>
          <div className="mt-2 text-sm text-slate-300">Use it with the DriftGuard SDK: <code>DriftGuardClient(base_url, api_key)</code></div>
          <button className="btn-secondary mt-3" onClick={() => setCreatedKey(null)}>Dismiss</button>
        </div>
      )}

      {show && (
        <div className="card max-w-xl space-y-3">
          <div>
            <label className="label">Name</label>
            <input className="input" value={form.name} onChange={e=>setForm({...form, name:e.target.value})} placeholder="fraud-detection" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Version</label>
              <input className="input" value={form.version} onChange={e=>setForm({...form, version:e.target.value})} />
            </div>
            <div>
              <label className="label">Task type</label>
              <select className="input" value={form.task_type} onChange={e=>setForm({...form, task_type:e.target.value})}>
                <option value="classification">classification</option>
                <option value="regression">regression</option>
              </select>
            </div>
          </div>
          <button className="btn" disabled={!form.name || create.isPending} onClick={() => create.mutate()}>{create.isPending ? 'Creating...' : 'Create'}</button>
          {create.error && <div className="text-rose-400 text-sm">{String(create.error)}</div>}
        </div>
      )}

      {isLoading && <div className="text-slate-400">Loading models...</div>}
      {error && <div className="text-rose-400">Failed to load models: {String(error)}</div>}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {models?.map((m: any) => (
          <Link to={`/models/${m.id}`} key={m.id} className="card hover:border-cyan-700 transition-colors">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="font-semibold text-lg">{m.name}</div>
                <div className="text-slate-400 text-sm">v{m.version} · {m.task_type}</div>
              </div>
              {badge(m.latest_status, m.health_score)}
            </div>
            <div className="mt-4 text-xs text-slate-400 space-y-1">
              <div>API key: <code>{m.api_key_prefix}...</code></div>
              <div>Window: {m.window_size} · Check every {m.check_interval_minutes}m</div>
              <div>Created: {new Date(m.created_at).toLocaleString()}</div>
            </div>
          </Link>
        ))}
      </div>

      {!isLoading && models?.length === 0 && (
        <div className="card text-slate-400">
          No models yet. Create one, then use the SDK to register a baseline and log predictions. See the onboarding snippet on a model page.
        </div>
      )}
    </div>
  )
}
