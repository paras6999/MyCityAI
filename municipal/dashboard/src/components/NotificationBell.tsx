import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowUpCircle,
  Bell,
  BellRing,
  CalendarOff,
  CheckCheck,
  type LucideIcon,
  Scale,
  ShieldQuestion,
  Undo2,
  UserCheck,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'

import { listNotifications, markAllNotificationsRead, markNotificationRead } from '../api/notifications'
import type { StaffNotification, StaffRole } from '../api/types'
import { formatDateTime } from '../lib/format'

const KIND: Record<StaffNotification['type'], { icon: LucideIcon; tone: string }> = {
  reminder: { icon: BellRing, tone: 'bg-warning-bg text-warning' },
  escalation: { icon: ArrowUpCircle, tone: 'bg-accent-light text-accent' },
  appeal: { icon: Scale, tone: 'bg-danger-bg text-danger' },
  review: { icon: ShieldQuestion, tone: 'bg-info-bg text-info' },
  assignment: { icon: UserCheck, tone: 'bg-primary-light text-primary' },
  rework: { icon: Undo2, tone: 'bg-danger-bg text-danger' },
  leave: { icon: CalendarOff, tone: 'bg-info-bg text-info' },
}

const DETAIL_BASE: Partial<Record<StaffRole, string>> = {
  officer: '/officer/complaints',
  dept_head: '/head/complaints',
  ward_rep: '/ward/complaints',
  mayor: '/mayor/complaints',
  admin: '/admin/complaints',
  auditor: '/audit/complaints',
}

/**
 * Saved reminders and escalations for the signed-in staff member (API.md §6.12), so nothing is
 * missed when they were offline. Refreshes on live events and every minute.
 */
export function NotificationBell({ role }: { role: StaffRole }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const panel = useRef<HTMLDivElement>(null)

  const { data } = useQuery({
    queryKey: ['notifications'],
    queryFn: listNotifications,
    refetchInterval: 60_000,
  })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['notifications'] })
  const readOne = useMutation({ mutationFn: markNotificationRead, onSuccess: refresh })
  const readAll = useMutation({ mutationFn: markAllNotificationsRead, onSuccess: refresh })

  useEffect(() => {
    if (!open) return
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === 'Escape' : !panel.current?.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])

  const unread = data?.unread ?? 0
  const base = DETAIL_BASE[role]

  function openItem(item: StaffNotification) {
    if (!item.read_at) readOne.mutate(item.id)
    setOpen(false)
    if (base && item.complaint_id) navigate(`${base}/${item.complaint_id}`)
    else if (base && item.type === 'leave') navigate(base.replace(/\/complaints$/, ''))
  }

  return (
    <div className="relative" ref={panel}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="relative flex h-8 w-8 items-center justify-center rounded-full text-muted hover:bg-surface hover:text-text"
        aria-label={t('bell.label', { count: unread })}
        aria-expanded={open}
      >
        <Bell size={18} aria-hidden />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-30 mt-2 w-[22rem] max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-border bg-surface shadow-lg">
          <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
            <span className="text-sm font-semibold">{t('bell.title')}</span>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => readAll.mutate()}
                className="flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
              >
                <CheckCheck size={14} aria-hidden />
                {t('bell.readAll')}
              </button>
            )}
          </div>
          <ul className="max-h-[26rem] divide-y divide-neutral-bg overflow-y-auto">
            {!data?.items.length && <li className="px-4 py-8 text-center text-sm text-muted">{t('bell.empty')}</li>}
            {data?.items.map((item) => {
              const { icon: Icon, tone } = KIND[item.type] ?? KIND.escalation
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => openItem(item)}
                    className={`flex w-full gap-3 px-4 py-3 text-left hover:bg-neutral-bg ${item.read_at ? '' : 'bg-primary-light/40'}`}
                  >
                    <span className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${tone}`}>
                      <Icon size={15} aria-hidden />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className={`block text-sm ${item.read_at ? '' : 'font-semibold'}`}>{item.title}</span>
                      {item.body && <span className="line-clamp-2 block text-xs text-muted">{item.body}</span>}
                      <span className="mt-0.5 block text-[11px] text-faint">{formatDateTime(item.created_at)}</span>
                    </span>
                    {!item.read_at && <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-primary" aria-label={t('bell.unread')} />}
                  </button>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </div>
  )
}
