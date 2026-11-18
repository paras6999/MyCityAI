import { api } from './client'
import type { Category, Department } from './types'

// Monthly Right to Public Services register (API.md §6.17)

export interface RtsRow {
  code: string
  received_at: string
  category: Category
  department: Department
  ward: number | null
  designated_officer: string | null
  time_limit_hours: number
  due_at: string
  outcome: 'resolved' | 'rejected' | 'pending'
  disposed_at: string | null
  within_time_limit: boolean
  hours_taken: number
  delay_hours: number
  escalation_level: number
  reports: number
  appeal_level: 0 | 1 | 2
  appeal_decision: 'upheld' | 'overturned' | null
}

export interface RtsSummary {
  department: Department
  received: number
  disposed_in_time: number
  disposed_late: number
  pending_in_time: number
  pending_late: number
  rejected: number
  first_appeals: number
  second_appeals: number
  appeals_accepted: number
  in_time_rate: number | null
}

export interface RtsRegister {
  month: string
  generated_at: string
  summary: RtsSummary[]
  items: RtsRow[]
}

export async function getRtsRegister(month: string): Promise<RtsRegister> {
  const { data } = await api.get<RtsRegister>('/staff/reports/rts-register', { params: { month } })
  return data
}

export async function downloadRtsCsv(month: string): Promise<void> {
  const response = await api.get<Blob>('/staff/reports/rts-register.csv', {
    params: { month },
    responseType: 'blob',
  })
  const url = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = url
  link.download = `rts-register-${month}.csv`
  link.click()
  URL.revokeObjectURL(url)
}
