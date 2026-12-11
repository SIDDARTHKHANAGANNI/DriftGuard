import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { api, setToken } from '../api'

export default function Login() {
  const nav = useNavigate()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('demo@driftguard.dev')
  const [password, setPassword] = useState('demo12345')
  const [workspace, setWorkspace] = useState('My Workspace')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null); setLoading(true)
    try {
      const res = mode === 'login'
        ? await api.login(email, password)
        : await api.register(email, password, workspace)
      setToken(res.access_token)
      nav('/')
    } catch (err: any) {
      setError(err.message || 'Failed')
    } finally { setLoading(false) }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="w-full max-w-md card">
        <div className="mb-6">
          <div className="text-cyan-400 font-semibold tracking-wide">DriftGuard</div>
          <h1 className="text-2xl font-semibold mt-1">{mode === 'login' ? 'Sign in' : 'Create account'}</h1>
          <p className="text-slate-400 text-sm mt-1">Self-hosted ML monitoring and drift detection.</p>
        </div>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <label className="label">Email</label>
            <input className="input" value={email} onChange={e=>setEmail(e.target.value)} type="email" required />
          </div>
          <div>
            <label className="label">Password</label>
            <input className="input" value={password} onChange={e=>setPassword(e.target.value)} type="password" required />
          </div>
          {mode === 'register' && (
            <div>
              <label className="label">Workspace name</label>
              <input className="input" value={workspace} onChange={e=>setWorkspace(e.target.value)} required />
            </div>
          )}
          {error && <div className="text-rose-400 text-sm">{error}</div>}
          <button className="btn w-full" disabled={loading}>{loading ? 'Please wait...' : (mode === 'login' ? 'Sign in' : 'Create account')}</button>
        </form>
        <div className="mt-4 text-sm text-slate-400">
          {mode === 'login' ? (
            <span>New here? <button className="text-cyan-400 hover:underline" onClick={()=>setMode('register')}>Create an account</button></span>
          ) : (
            <span>Already have an account? <button className="text-cyan-400 hover:underline" onClick={()=>setMode('login')}>Sign in</button></span>
          )}
        </div>
        <div className="mt-4 text-xs text-slate-500">Demo: demo@driftguard.dev / demo12345 (after seed)</div>
      </div>
    </div>
  )
}
