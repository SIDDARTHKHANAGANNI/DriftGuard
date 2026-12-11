import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../api'

export default function Alerts() {
  const qc = useQueryClient()
  const eventsQ = useQuery({ queryKey: ['all-events'], queryFn: () => api.listEvents() })
  const resolve = useMutation({ mutationFn: (id: string) => api.resolveEvent(id), onSuccess: () => qc.invalidateQueries({ queryKey: ['all-events'] }) })
  const events = eventsQ.data || []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Alert center</h1>
          <p className="text-slate-400 text-sm">All alert events across your models.</p>
        </div>
        <Link to="/" className="btn-secondary">Back to models</Link>
      </div>
      <div className="card">
        {eventsQ.isLoading && <div className="text-slate-400">Loading...</div>}
        <table className="table">
          <thead><tr><th>Time</th><th>Model</th><th>Severity</th><th>Detail</th><th>Status</th><th></th></tr></thead>
          <tbody>
            {events.map((e: any) => (
              <tr key={e.id}>
                <td className="whitespace-nowrap">{new Date(e.ts).toLocaleString()}</td>
                <td className="font-mono text-xs"><Link className="text-cyan-400 hover:underline" to={`/models/${e.model_id}`}>{e.model_id.slice(0,8)}...</Link></td>
                <td className={e.severity === 'critical' ? 'text-rose-400' : 'text-amber-400'}>{e.severity}</td>
                <td className="text-sm text-slate-300">{e.detail}</td>
                <td>{e.resolved ? 'resolved' : 'open'}</td>
                <td>{!e.resolved && <button className="text-cyan-400 text-sm" onClick={() => resolve.mutate(e.id)}>Resolve</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!eventsQ.isLoading && events.length === 0 && <div className="text-slate-400 text-sm py-4">No alert events yet.</div>}
      </div>
    </div>
  )
}
