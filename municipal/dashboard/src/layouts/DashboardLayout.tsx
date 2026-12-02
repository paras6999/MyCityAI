import { Building2, LoaderCircle, LogOut, Menu, UserCircle, X } from 'lucide-react'
import { Suspense, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

import type { StaffRole } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { NotificationBell } from '../components/NotificationBell'
import { useCity } from '../hooks/useCity'
import { useDashboardSocket } from '../hooks/useDashboardSocket'
import { NAVIGATION } from './navigation'

/**
 * Sidebar + header. On phones (below md) the sidebar is a slide-in menu opened from the header,
 * so officers can work from the field (upload proof) with the full screen width.
 */
export function DashboardLayout({ role }: { role: StaffRole }) {
  const { t } = useTranslation()
  const { user, logout } = useAuth()
  const socketStatus = useDashboardSocket(role)
  const { name: cityName } = useCity()
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <div className="flex min-h-screen">
      {menuOpen && (
        <button
          type="button"
          aria-label={t('nav.closeMenu')}
          onClick={() => setMenuOpen(false)}
          className="fixed inset-0 z-30 bg-black/40 md:hidden"
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-60 shrink-0 flex-col overflow-y-auto bg-navy px-3 py-5 text-slate-300 transition-transform md:static md:w-56 md:translate-x-0 print:hidden ${
          menuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="mb-6 flex items-center gap-2 px-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-white">
            <Building2 size={18} />
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-sm font-bold text-white">{t('app.name')}</div>
            <div className="text-[11px] text-sky-300">{t(`roles.${role}`)}</div>
            {cityName && <div className="text-[10px] text-slate-400">{cityName}</div>}
          </div>
          <button
            type="button"
            onClick={() => setMenuOpen(false)}
            className="rounded p-1 text-slate-400 hover:text-white md:hidden"
            aria-label={t('nav.closeMenu')}
          >
            <X size={18} />
          </button>
        </div>

        <nav className="space-y-1">
          {NAVIGATION[role].map(({ key, icon: Icon, path, end }) =>
            path ? (
              <NavLink
                key={key}
                to={path}
                end={end}
                onClick={() => setMenuOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm ${
                    isActive ? 'bg-primary-dark font-semibold text-white' : 'hover:bg-white/5'
                  }`
                }
              >
                <Icon size={17} aria-hidden />
                {t(`nav.${key}`)}
              </NavLink>
            ) : (
              <span
                key={key}
                className="flex cursor-not-allowed items-center gap-2.5 rounded-md px-2.5 py-2 text-sm text-slate-500"
                title={t('nav.comingSoon')}
              >
                <Icon size={17} aria-hidden />
                {t(`nav.${key}`)}
                <span className="ml-auto rounded bg-white/5 px-1.5 text-[10px] uppercase">
                  {t('nav.soon')}
                </span>
              </span>
            ),
          )}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-end gap-2 px-4 py-3 md:gap-3 md:px-6 md:py-4 print:hidden">
          <button
            type="button"
            onClick={() => setMenuOpen(true)}
            className="mr-auto flex items-center gap-2 rounded-md p-1.5 text-text hover:bg-surface md:hidden"
            aria-label={t('nav.openMenu')}
          >
            <Menu size={20} />
            <span className="text-sm font-semibold">{t('app.name')}</span>
          </button>
          <span
            className="flex items-center gap-1.5 text-xs text-muted"
            title={t(`live.${socketStatus}Hint`)}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                socketStatus === 'live' ? 'bg-success' : 'animate-pulse bg-warning'
              }`}
              aria-hidden
            />
            <span className="hidden sm:inline">{t(`live.${socketStatus}`)}</span>
          </span>
          <LanguageSwitch />
          {/* the auditor only reads; nothing is sent to them */}
          {role !== 'auditor' && <NotificationBell role={role} />}
          <span className="hidden items-center gap-2 rounded-full bg-surface px-3 py-1.5 text-xs shadow-sm sm:flex">
            <UserCircle size={16} className="text-muted" aria-hidden />
            {user?.name ?? t(`roles.${role}`)}
          </span>
          <button
            type="button"
            onClick={logout}
            className="flex items-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-medium text-muted hover:bg-surface hover:text-text"
            aria-label={t('common.logout')}
          >
            <LogOut size={15} aria-hidden />
            <span className="hidden sm:inline">{t('common.logout')}</span>
          </button>
        </header>
        <main className="min-w-0 flex-1 px-4 pb-8 md:px-6 print:p-0">
          <Suspense fallback={<LoaderCircle className="mx-auto mt-16 animate-spin text-muted" />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  )
}
