import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, BarChart, Bar, Legend, AreaChart, Area } from 'recharts'
import { api } from '../api'

const tabs = ['Overview', 'Feature Drift', 'Predictions', 'Performance', 'Alerts', 'Retrain', 'Settings'] as const
type Tab = typeof tabs[number]

function Stat({ label, value }: { label: string; value: string | number }) {
  return <div className="card"><div className="text-slate-400 text-xs uppercase tracking-wide">{label}</div><div className="text-2xl font-semibold mt-1">{value}</div></div>
}

function statusColor(s?: string) {
  return s === 'critical' ? 'text-rose-400' : s === 'warn' || s === 'warning' ? 'text-amber-400' : 'text-emerald-400'
}

export default function ModelDetail() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const [tab, setTab] = useState<Tab>('Overview')
  const modelQ = useQuery({ queryKey: ['model', id], queryFn: () => api.getModel(id) })
  const healthQ = useQuery({ queryKey: ['health', id], queryFn: () => api.modelHealth(id) })
  const reportsQ = useQuery({ queryKey: ['reports', id], queryFn: () => api.driftReports(id) })
  const metricsQ = useQuery({ queryKey: ['metrics', id], queryFn: () => api.metrics(id) })
  const recsQ = useQuery({ queryKey: ['recs', id], queryFn: () => api.recommendations(id) })
  const predsQ = useQuery({ queryKey: ['preds', id], queryFn: () => api.recentPredictions(id) })
  const rulesQ = useQuery({ queryKey: ['rules', id], queryFn: () => api.listRules(id), enabled: tab === 'Alerts' || tab === 'Settings' })
  const eventsQ = useQuery({ queryKey: ['events', id], queryFn: () => api.listEvents(id), enabled: tab === 'Alerts' })

  const check = useMutation({ mutationFn: () => api.triggerCheck(id), onSuccess: () => { qc.invalidateQueries({queryKey:['reports',id]}); qc.invalidateQueries({queryKey:['metrics',id]}); qc.invalidateQueries({queryKey:['health',id]}); qc.invalidateQueries({queryKey:['recs',id]}); } })
  const update = useMutation({ mutationFn: (payload: any) => api.updateModel(id, payload), onSuccess: () => qc.invalidateQueries({queryKey:['model',id]}) })

  const model = modelQ.data
  const health = healthQ.data
  const reports = reportsQ.data || []
  const metrics = metricsQ.data || []
  const recs = recsQ.data || []
  const preds = predsQ.data || []
  const latestReport = reports[0]

  const driftTimeline = [...reports].reverse().map((r: any) => ({ time: new Date(r.window_end).toLocaleTimeString(), score: r.overall_score, status: r.status }))
  const metricNames = Array.from(new Set(metrics.map((m: any) => m.metric_name))).filter((n: any) => !n.startsWith('drift_') && n !== 'performance_decay_score')
  const [selectedMetric, setSelectedMetric] = useState<string>('')
  const activeMetric = selectedMetric || (metricNames[0] as string) || ''
  const metricSeries = metrics.filter((m: any) => m.metric_name === activeMetric).map((m: any) => ({ time: new Date(m.ts).toLocaleTimeString(), value: m.value })).reverse()

  const predSeries = preds.map((p: any) => ({ time: new Date(p.ts).toLocaleTimeString(), prediction: p.prediction ?? 0, proba: p.prediction_proba ?? null }))

  const featureEntries = latestReport ? Object.entries(latestReport.feature_results?.features || {}) : []
  const topFeatures = (latestReport?.feature_results?.root_cause?.top_features || []).slice(0, 8)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <Link to="/" className="text-slate-400 text-sm hover:text-slate-200">← Back to models</Link>
          <h1 className="text-2xl font-semibold mt-1">{model?.name || 'Model'} <span className="text-slate-400 text-base">v{model?.version}</span></h1>
          <div className="text-slate-400 text-sm">{model?.task_type} · key {model?.api_key_prefix}...</div>
        </div>
        <div className="flex gap-2">
          <button className="btn-secondary" onClick={() => { modelQ.refetch(); healthQ.refetch(); reportsQ.refetch(); metricsQ.refetch(); recsQ.refetch(); }}>Refresh</button>
          <button className="btn" onClick={() => check.mutate()} disabled={check.isPending}>{check.isPending ? 'Running...' : 'Run drift check'}</button>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Stat label="Health score" value={health ? health.health_score.toFixed(1) : '—'} />
        <Stat label="Status" value={health?.status || '—'} />
        <Stat label="Drift score" value={health?.latest_drift_score != null ? Number(health.latest_drift_score).toFixed(3) : '—'} />
        <Stat label="Open alerts" value={health?.open_alerts ?? '—'} />
      </div>

      <div className="flex gap-2 border-b border-slate-800 pb-2 overflow-x-auto">
        {tabs.map(t => <button key={t} className={`px-3 py-2 text-sm rounded-t ${tab===t ? 'bg-slate-800 text-cyan-300' : 'text-slate-400 hover:text-slate-200'}`} onClick={() => setTab(t)}>{t}</button>)}
      </div>

      {tab === 'Overview' && (
        <div className="space-y-4">
          <div className="card">
            <h2 className="font-semibold mb-3">Drift score over time</h2>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={driftTimeline}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} domain={[0, 1]} />
                  <Tooltip />
                  <Area type="monotone" dataKey="score" stroke="#22d3ee" fill="#22d3ee" fillOpacity={0.15} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div className="card">
            <h2 className="font-semibold mb-2">Latest report summary</h2>
            {latestReport ? (
              <div className="space-y-2 text-sm">
                <div className={statusColor(latestReport.status)}>Status: {latestReport.status} (score {Number(latestReport.overall_score).toFixed(3)})</div>
                <p className="text-slate-300 whitespace-pre-wrap">{latestReport.summary}</p>
                <div className="text-slate-400">Window: {new Date(latestReport.window_start).toLocaleString()} → {new Date(latestReport.window_end).toLocaleString()}</div>
              </div>
            ) : <div className="text-slate-400 text-sm">No drift reports yet. Log predictions and run a check.</div>}
          </div>
          {topFeatures.length > 0 && (
            <div className="card">
              <h2 className="font-semibold mb-3">Top drifting features (importance-weighted)</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={topFeatures} layout="vertical" margin={{ left: 40 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis type="number" stroke="#94a3b8" fontSize={12} domain={[0, 1]} />
                    <YAxis type="category" dataKey="feature" stroke="#94a3b8" fontSize={12} width={120} />
                    <Tooltip />
                    <Bar dataKey="drift_score" fill="#f59e0b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'Feature Drift' && (
        <div className="space-y-4">
          <div className="card">
            <h2 className="font-semibold mb-3">Per-feature drift</h2>
            {!latestReport && <div className="text-slate-400 text-sm">No report yet.</div>}
            {latestReport && (
              <table className="table">
                <thead><tr><th>Feature</th><th>Type</th><th>Severity</th><th>Drift score</th><th>Missing rate</th><th>Top test</th></tr></thead>
                <tbody>
                  {featureEntries.map(([name, info]: any) => {
                    const top = [...(info.detectors||[])].sort((a:any,b:any)=>(b.score||0)-(a.score||0))[0]
                    return <tr key={name}>
                      <td className="font-mono text-xs">{name}</td>
                      <td>{info.type}</td>
                      <td className={statusColor(info.severity)}>{info.severity}</td>
                      <td>{Number(info.drift_score).toFixed(3)}</td>
                      <td>{(Number(info.missing_rate)*100).toFixed(1)}%</td>
                      <td className="text-slate-400 text-xs">{top ? `${top.name} (stat=${top.statistic?.toFixed?.(3) ?? 'n/a'}, p=${top.p_value?.toFixed?.(3) ?? 'n/a'})` : '—'}</td>
                    </tr>
                  })}
                </tbody>
              </table>
            )}
          </div>
          {latestReport && featureEntries.slice(0, 6).map(([name, info]: any) => (
            <div key={name} className="card">
              <h3 className="font-medium mb-2">{name} <span className={`text-sm ${statusColor(info.severity)}`}>({info.severity}, score {Number(info.drift_score).toFixed(3)})</span></h3>
              {info.current_summary?.hist ? (
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={(info.current_summary.hist.counts || []).map((c: number, i: number) => ({ bin: i, count: c }))}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="bin" stroke="#94a3b8" fontSize={12} />
                      <YAxis stroke="#94a3b8" fontSize={12} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#22d3ee" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : info.current_summary?.freqs ? (
                <div className="text-xs text-slate-300 font-mono">{JSON.stringify(info.current_summary.freqs)}</div>
              ) : <div className="text-slate-400 text-sm">No distribution summary available.</div>}
            </div>
          ))}
        </div>
      )}

      {tab === 'Predictions' && (
        <div className="card">
          <h2 className="font-semibold mb-3">Recent predictions</h2>
          <div className="h-72 mb-4">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={predSeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip />
                <Line type="monotone" dataKey="prediction" stroke="#22d3ee" dot={false} />
                <Line type="monotone" dataKey="proba" stroke="#a78bfa" dot={false} />
                <Legend />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="overflow-auto max-h-80">
            <table className="table">
              <thead><tr><th>Time</th><th>Request ID</th><th>Prediction</th><th>Proba</th></tr></thead>
              <tbody>
                {[...preds].reverse().slice(0,50).map((p:any) => (
                  <tr key={p.id}><td>{new Date(p.ts).toLocaleString()}</td><td className="font-mono text-xs">{p.request_id}</td><td>{String(p.prediction)}</td><td>{p.prediction_proba ?? '—'}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'Performance' && (
        <div className="card space-y-4">
          <div className="flex items-center gap-3">
            <h2 className="font-semibold">Performance metrics</h2>
            <select className="input max-w-xs" value={activeMetric} onChange={e=>setSelectedMetric(e.target.value)}>
              {metricNames.map((n: any) => <option key={n} value={n}>{n}</option>)}
            </select>
          </div>
          {metricNames.length === 0 && <div className="text-slate-400 text-sm">No performance metrics yet. Log ground-truth labels and run a check.</div>}
          {activeMetric && (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={metricSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} />
                  <Tooltip />
                  <Line type="monotone" dataKey="value" stroke="#34d399" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}

      {tab === 'Alerts' && <AlertsTab modelId={id} rules={rulesQ.data||[]} events={eventsQ.data||[]} onChanged={() => { qc.invalidateQueries({queryKey:['rules',id]}); qc.invalidateQueries({queryKey:['events',id]}); }} />}
      {tab === 'Retrain' && (
        <div className="space-y-4">
          <div className="card">
            <h2 className="font-semibold mb-2">Retrain recommendation</h2>
            {recs.length === 0 ? <div className="text-slate-400 text-sm">No recommendations yet. Run a drift check.</div> : (
              <div className="space-y-3">
                {recs.map((r: any) => (
                  <div key={r.id} className="border border-slate-800 rounded-lg p-3">
                    <div className="flex items-center gap-3">
                      <span className={`font-semibold uppercase ${r.action==='retrain'?'text-rose-400':r.action==='investigate'?'text-amber-400':'text-emerald-400'}`}>{r.action}</span>
                      <span className="text-slate-400 text-sm">severity: {r.severity}</span>
                      <span className="text-slate-400 text-sm">confidence: {(r.confidence*100).toFixed(0)}%</span>
                      <span className="text-slate-500 text-xs ml-auto">{new Date(r.ts).toLocaleString()}</span>
                    </div>
                    <p className="text-sm text-slate-300 mt-2">{r.reasoning}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'Settings' && <SettingsTab model={model} onSave={(p:any)=>update.mutate(p)} saving={update.isPending} />}
    </div>
  )
}

function AlertsTab({ modelId, rules, events, onChanged }: any) {
  const [form, setForm] = useState({ metric: 'overall_drift', operator: 'gt', threshold: 0.3, channel: 'in_app', cooldown_minutes: 30, email: '', webhook_url: '' })
  const create = useMutation({ mutationFn: () => api.createRule(modelId, { ...form, email: form.email || null, webhook_url: form.webhook_url || null }), onSuccess: onChanged })
  const del = useMutation({ mutationFn: (id: string) => api.deleteRule(id), onSuccess: onChanged })
  const resolve = useMutation({ mutationFn: (id: string) => api.resolveEvent(id), onSuccess: onChanged })
  return (
    <div className="space-y-4">
      <div className="card space-y-3">
        <h2 className="font-semibold">Create alert rule</h2>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          <div><label className="label">Metric</label><input className="input" value={form.metric} onChange={e=>setForm({...form, metric:e.target.value})} placeholder="overall_drift or auc" /></div>
          <div><label className="label">Operator</label><select className="input" value={form.operator} onChange={e=>setForm({...form, operator:e.target.value})}><option value="gt">gt</option><option value="gte">gte</option><option value="lt">lt</option><option value="lte">lte</option></select></div>
          <div><label className="label">Threshold</label><input className="input" type="number" step="0.01" value={form.threshold} onChange={e=>setForm({...form, threshold:Number(e.target.value)})} /></div>
          <div><label className="label">Channel</label><select className="input" value={form.channel} onChange={e=>setForm({...form, channel:e.target.value})}><option value="in_app">in_app</option><option value="email">email</option><option value="webhook">webhook</option></select></div>
          <div><label className="label">Email (for email channel)</label><input className="input" value={form.email} onChange={e=>setForm({...form, email:e.target.value})} /></div>
          <div><label className="label">Webhook URL</label><input className="input" value={form.webhook_url} onChange={e=>setForm({...form, webhook_url:e.target.value})} /></div>
        </div>
        <button className="btn" onClick={()=>create.mutate()} disabled={create.isPending}>Add rule</button>
      </div>
      <div className="card">
        <h2 className="font-semibold mb-2">Rules</h2>
        <table className="table"><thead><tr><th>Metric</th><th>Condition</th><th>Channel</th><th>Cooldown</th><th></th></tr></thead>
          <tbody>{rules.map((r:any)=>(<tr key={r.id}><td>{r.metric}</td><td>{r.operator} {r.threshold}</td><td>{r.channel}</td><td>{r.cooldown_minutes}m</td><td><button className="text-rose-400 text-sm" onClick={()=>del.mutate(r.id)}>Delete</button></td></tr>))}</tbody>
        </table>
      </div>
      <div className="card">
        <h2 className="font-semibold mb-2">Alert events</h2>
        <table className="table"><thead><tr><th>Time</th><th>Severity</th><th>Detail</th><th>Status</th><th></th></tr></thead>
          <tbody>{events.map((e:any)=>(<tr key={e.id}><td>{new Date(e.ts).toLocaleString()}</td><td className={statusColor(e.severity)}>{e.severity}</td><td className="text-sm text-slate-300">{e.detail}</td><td>{e.resolved?'resolved':'open'}</td><td>{!e.resolved && <button className="text-cyan-400 text-sm" onClick={()=>resolve.mutate(e.id)}>Resolve</button>}</td></tr>))}</tbody>
        </table>
      </div>
    </div>
  )
}

function SettingsTab({ model, onSave, saving }: any) {
  const [windowSize, setWindowSize] = useState(model?.window_size || 200)
  const [interval, setInterval] = useState(model?.check_interval_minutes || 5)
  return (
    <div className="card max-w-xl space-y-3">
      <h2 className="font-semibold">Monitoring settings</h2>
      <div><label className="label">Window size (events)</label><input className="input" type="number" value={windowSize} onChange={e=>setWindowSize(Number(e.target.value))} /></div>
      <div><label className="label">Check interval (minutes)</label><input className="input" type="number" value={interval} onChange={e=>setInterval(Number(e.target.value))} /></div>
      <button className="btn" disabled={saving} onClick={()=>onSave({ window_size: windowSize, check_interval_minutes: interval })}>{saving ? 'Saving...' : 'Save settings'}</button>
      <div className="text-xs text-slate-400">Thresholds for detector severity are configured in code defaults (PSI 0.1/0.2, KS p&lt;0.05/0.01, JS 0.1/0.2). Window size and check interval are per-model.</div>
    </div>
  )
}
