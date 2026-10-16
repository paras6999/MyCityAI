import type { TFunction } from 'i18next'

import { type ComplaintFilters, listComplaints } from '../api/complaints'
import type { Complaint, Ward } from '../api/types'
import { hoursUntil, wardLabel } from './format'

// Excel export of the complaint queue. Uses GET /staff/complaints (API.md §6.2) page by page,
// so the backend's role scope applies; nothing new on the server.

const PAGE = 100 // largest page the API allows
const MAX_ROWS = 5000

export async function fetchAllComplaints(filters: ComplaintFilters): Promise<Complaint[]> {
  const rows: Complaint[] = []
  for (let page = 1; rows.length < MAX_ROWS; page++) {
    const data = await listComplaints({ ...filters, page, page_size: PAGE })
    rows.push(...data.items)
    if (rows.length >= data.total || data.items.length === 0) break
  }
  return rows.slice(0, MAX_ROWS)
}

/**
 * One CSV cell. Quotes when needed, and neutralises text that Excel would run as a formula
 * (citizen descriptions are untrusted: "=HYPERLINK(...)" must stay text).
 */
function cell(value: string | number | null | undefined): string {
  let text = value === null || value === undefined ? '' : String(value)
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

/** Local date and time as "2026-10-17 09:30", which Excel reads as a date. */
function excelTime(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function complaintsCsv(rows: Complaint[], wards: Map<number, Ward>, t: TFunction): string {
  const now = Date.now()
  const header = [
    t('export.col.code'),
    t('export.col.reported'),
    t('export.col.category'),
    t('export.col.department'),
    t('export.col.ward'),
    t('export.col.status'),
    t('export.col.priority'),
    t('export.col.deadline'),
    t('export.col.overdue'),
    t('export.col.escalation'),
    t('export.col.assignedTo'),
    t('export.col.reports'),
    t('export.col.address'),
    t('export.col.description'),
    t('export.col.resolved'),
    t('export.col.rating'),
  ]
  const open = (c: Complaint) => !['resolved', 'closed', 'rejected', 'merged'].includes(c.status)
  const lines = rows.map((c) => {
    const ward = c.location.ward_id ? wards.get(c.location.ward_id) : undefined
    return [
      c.code,
      excelTime(c.created_at),
      t(`category.${c.category}`, { defaultValue: c.category }),
      t(`departments.${c.department}`, { defaultValue: c.department }),
      ward ? wardLabel(ward) : '',
      t(`status.${c.status}`, { defaultValue: c.status }),
      `${t(`priority.${c.priority_level}`, { defaultValue: c.priority_level })} (${c.priority_score})`,
      excelTime(c.sla_due_at),
      open(c) && hoursUntil(c.sla_due_at, now) < 0 ? t('export.yes') : '',
      c.escalation_level ? t(`escalation.level${c.escalation_level}`, { defaultValue: '' }) : '',
      c.assigned_to?.name ?? '',
      c.duplicate_count + 1,
      c.location.address,
      c.description,
      excelTime(c.resolved_at),
      c.feedback?.rating ?? '',
    ]
      .map(cell)
      .join(',')
  })
  return [header.map(cell).join(','), ...lines].join('\r\n')
}

/** Saves a CSV with a UTF-8 BOM so Excel shows मराठी text correctly. */
export function downloadCsv(filename: string, csv: string) {
  const blob = new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** "MyCityAI_complaints_2026-10-17.csv" */
export function exportFilename(prefix: string): string {
  return `MyCityAI_${prefix}_${excelTime(new Date().toISOString()).slice(0, 10)}.csv`
}
