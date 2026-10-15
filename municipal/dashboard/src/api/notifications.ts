import { api } from './client'
import type { StaffNotification } from './types'

// Dashboard bell: saved reminders and escalations (API.md §6.12).

export async function listNotifications(): Promise<{ items: StaffNotification[]; unread: number }> {
  const { data } = await api.get<{ items: StaffNotification[]; unread: number }>('/staff/notifications')
  return data
}

export async function markNotificationRead(id: number): Promise<void> {
  await api.post(`/staff/notifications/${id}/read`)
}

export async function markAllNotificationsRead(): Promise<void> {
  await api.post('/staff/notifications/read-all')
}
