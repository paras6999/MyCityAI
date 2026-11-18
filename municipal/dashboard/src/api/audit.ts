import { api } from './client'
import type { Page } from './types'

// Audit trail (API.md §6.15): every sign-in, staff action, personal-data view and refused request,
// hash-chained so any change is detectable. Admin (commissioner / chief officer) and auditor only.

export interface AuditEntry {
  id: number
  at: string
  actor_id: number | null
  actor_role: string | null
  actor_name: string | null
  action: string
  method: string | null
  route: string | null
  entity_type: string | null
  entity_id: string | null
  status_code: number | null
  ip: string | null
  user_agent: string | null
  details: Record<string, unknown> | null
  prev_hash: string
  hash: string
}

export interface AuditFilters {
  actor?: string
  action?: string
  entity_id?: string
  /** YYYY-MM-DD, Indian calendar day */
  since?: string
  until?: string
}

export interface AuditVerify {
  ok: boolean
  checked: number
  first_bad_id: number | null
  last_hash: string | null
}

function clean(filters: AuditFilters): AuditFilters {
  return Object.fromEntries(Object.entries(filters).filter(([, v]) => v)) as AuditFilters
}

export async function getAuditLog(filters: AuditFilters, page: number): Promise<Page<AuditEntry>> {
  const { data } = await api.get<Page<AuditEntry>>('/audit/log', {
    params: { ...clean(filters), page, page_size: 50 },
  })
  return data
}

export async function verifyAuditLog(): Promise<AuditVerify> {
  const { data } = await api.get<AuditVerify>('/audit/verify')
  return data
}

/** Downloads the CSV (with hashes) through the signed-in session. */
export async function downloadAuditCsv(filters: AuditFilters): Promise<void> {
  const response = await api.get<Blob>('/audit/log.csv', { params: clean(filters), responseType: 'blob' })
  const url = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = url
  link.download = `mycityai-audit-${filters.since ?? 'all'}-${filters.until ?? 'now'}.csv`
  link.click()
  URL.revokeObjectURL(url)
}
