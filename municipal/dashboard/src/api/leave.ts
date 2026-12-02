import { api } from './client'
import type { LeaveRequest, LeaveStatus } from './types'

// Officer leave, approved by the head of department (API.md §6.18).

export async function listLeave(status?: LeaveStatus): Promise<LeaveRequest[]> {
  const { data } = await api.get<{ items: LeaveRequest[] }>('/staff/leave', {
    params: status ? { status } : undefined,
  })
  return data.items
}

/** Officer: ask for leave. Dates are YYYY-MM-DD, inclusive. */
export async function requestLeave(body: {
  start_date: string
  end_date: string
  reason: string
}): Promise<LeaveRequest> {
  const { data } = await api.post<LeaveRequest>('/staff/leave', body)
  return data
}

/** Head of department / admin: approve or reject (a note is required to reject). */
export async function decideLeave(
  id: number,
  decision: 'approve' | 'reject',
  note?: string,
): Promise<LeaveRequest> {
  const { data } = await api.post<LeaveRequest>(`/staff/leave/${id}/decide`, {
    decision,
    note: note || null,
  })
  return data
}

/** Officer: withdraw a pending request or cancel approved leave that has not ended. */
export async function cancelLeave(id: number): Promise<LeaveRequest> {
  const { data } = await api.post<LeaveRequest>(`/staff/leave/${id}/cancel`)
  return data
}
