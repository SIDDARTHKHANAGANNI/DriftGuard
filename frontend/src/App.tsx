import { Routes, Route, Navigate } from 'react-router-dom'
import Login from './pages/Login'
import Models from './pages/Models'
import ModelDetail from './pages/ModelDetail'
import Alerts from './pages/Alerts'
import Onboarding from './pages/Onboarding'
import { RequireAuth } from './components/RequireAuth'

export default function App() {
  return (
    <div className="min-h-screen">
      <div className="border-b border-slate-800 bg-slate-950/80 backdrop-blur sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
          <a href="/" className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-cyan-600 flex items-center justify-center font-bold">DG</div>
            <span className="font-semibold">DriftGuard</span>
          </a>
          <div className="text-xs text-slate-400">Self-hosted ML monitoring</div>
        </div>
      </div>
      <div className="max-w-7xl mx-auto px-4 py-6">
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<RequireAuth />}>
            <Route path="/" element={<Models />} />
            <Route path="/models/:id" element={<ModelDetail />} />
            <Route path="/alerts" element={<Alerts />} />
            <Route path="/onboarding" element={<Onboarding />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </div>
  )
}
