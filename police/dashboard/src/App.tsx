import { AlertTriangle, ClipboardList, FileLock2, LayoutGrid, LogOut, Route, Send, ShieldCheck } from 'lucide-react'
import type { ReactNode } from 'react'
import { Navigate, NavLink, Outlet, Route as Path, Routes, useNavigate } from 'react-router-dom'

import { ALERT_LABEL, type Role } from './api'
import { useAuth } from './auth'
import { AlertsPage } from './pages/AlertsPage'
import { AuditPage } from './pages/AuditPage'
import { BridgePage } from './pages/BridgePage'
import { EvidencePage } from './pages/EvidencePage'
import { LivePage } from './pages/LivePage'
import { LoginPage } from './pages/LoginPage'
import { RoadsPage } from './pages/RoadsPage'
import { useLiveAlerts } from './useLiveAlerts'

const NAV: { to: string; label: string; icon: ReactNode; roles: Role[] }[] = [
  { to: '/live', label: 'Live cameras', icon: <LayoutGrid size={18} />, roles: ['operator', 'supervisor', 'admin'] },
  { to: '/alerts', label: 'Alerts', icon: <AlertTriangle size={18} />, roles: ['operator', 'supervisor', 'admin'] },
  { to: '/evidence', label: 'Evidence', icon: <FileLock2 size={18} />, roles: ['operator', 'supervisor', 'admin'] },
  { to: '/roads', label: 'Road closures', icon: <Route size={18} />, roles: ['operator', 'supervisor', 'admin'] },
  { to: '/bridge', label: 'Municipal bridge', icon: <Send size={18} />, roles: ['supervisor', 'admin'] },
  { to: '/audit', label: 'Audit log', icon: <ClipboardList size={18} />, roles: ['supervisor', 'admin'] },
]

function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { latest, dismiss, live } = useLiveAlerts()
  if (!user) return <Navigate to="/login" replace />

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-56 shrink-0 flex-col border-r border-border bg-surface px-3 py-5">
        <div className="mb-6 flex items-center gap-2 px-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-white">
            <ShieldCheck size={18} />
          </span>
          <div>
            <div className="text-sm font-bold">Police Control Room</div>
            <div className="text-[11px] text-muted">MyCityAI · {user.role}</div>
          </div>
        </div>
        <nav className="space-y-1">
          {NAV.filter((n) => n.roles.includes(user.role)).map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm ${isActive ? 'bg-surface-2 font-semibold text-text' : 'text-muted hover:bg-surface-2'}`
              }
            >
              {n.icon}
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto space-y-3 px-2 text-xs">
          <div className="rounded-md bg-norec-bg px-2.5 py-2 text-norec">
            Live view only — not recorded. Clips are saved only with supervisor approval.
          </div>
          <div className={live ? 'text-ok' : 'text-alert-amber'}>{live ? '● Live alerts connected' : '○ Reconnecting…'}</div>
          <div className="text-muted">{user.name}</div>
          <button type="button" onClick={logout} className="flex items-center gap-1.5 text-muted hover:text-text">
            <LogOut size={14} /> Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-5">
        {latest && (
          <div role="alert" className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-alert-red/60 bg-alert-red/15 px-4 py-2.5 text-sm">
            <span>
              <strong>{ALERT_LABEL[latest.type]}</strong> at {latest.location.area}
              {latest.simulated ? ' (simulated drill)' : ''}
            </span>
            <span className="flex gap-2">
              <button
                type="button"
                className="rounded-md bg-alert-red px-3 py-1 text-xs font-semibold text-white"
                onClick={() => {
                  dismiss()
                  navigate('/alerts')
                }}
              >
                Open alerts
              </button>
              <button type="button" className="text-xs text-muted" onClick={dismiss}>
                Hide
              </button>
            </span>
          </div>
        )}
        <Outlet />
      </main>
    </div>
  )
}

function Guard({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth()
  return user && roles.includes(user.role) ? children : <Navigate to="/live" replace />
}

export default function App() {
  const { loading } = useAuth()
  if (loading) return <div className="p-8 text-muted">Loading…</div>
  return (
    <Routes>
      <Path path="/login" element={<LoginPage />} />
      <Path element={<Layout />}>
        <Path path="/live" element={<LivePage />} />
        <Path path="/alerts" element={<AlertsPage />} />
        <Path path="/evidence" element={<EvidencePage />} />
        <Path path="/roads" element={<RoadsPage />} />
        <Path path="/bridge" element={<Guard roles={['supervisor', 'admin']}><BridgePage /></Guard>} />
        <Path path="/audit" element={<Guard roles={['supervisor', 'admin']}><AuditPage /></Guard>} />
      </Path>
      <Path path="*" element={<Navigate to="/live" replace />} />
    </Routes>
  )
}
