import { Navigate, Outlet } from 'react-router-dom'
import { getToken } from '../api'

export function RequireAuth() {
  const token = getToken()
  if (!token) return <Navigate to="/login" replace />
  return <Outlet />
}
