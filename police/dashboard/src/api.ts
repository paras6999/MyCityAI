import axios, { AxiosError } from 'axios'

// Police backend only (API.md §12). Separate users, token and server from the municipal system.
export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:9000/api/v1'
const TOKEN_KEY = 'mycityai-police-token'

export const tokenStore = {
  get: (): string | null => {
    try {
      return localStorage.getItem(TOKEN_KEY)
    } catch {
      return null
    }
  },
  set: (token: string | null) => {
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token)
      else localStorage.removeItem(TOKEN_KEY)
    } catch {
      // private window: the session just won't survive a reload
    }
  },
}

export const api = axios.create({ baseURL: API_URL, timeout: 30000 })
api.interceptors.request.use((config) => {
  const token = tokenStore.get()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
api.interceptors.response.use(undefined, (error: AxiosError) => {
  if (error.response?.status === 401 && tokenStore.get()) {
    tokenStore.set(null)
    window.location.assign('/login')
  }
  return Promise.reject(error)
})

export function errorText(error: unknown): string {
  const body = (error as AxiosError<{ error?: { message?: string } }>)?.response?.data?.error
  return body?.message ?? 'Something went wrong. Is the police backend running?'
}

export type Role = 'operator' | 'supervisor' | 'admin'
export interface User { id: number; username: string; name: string; role: Role }
export interface Person { id: number; name: string }

export interface Camera {
  id: string
  name: string
  lat: number
  lng: number
  online: boolean
  recording: boolean
  vehicles: number | null
  people: number | null
  est_speed_kmph: number | null
  stream_path: string
}

export type AlertType = 'accident' | 'congestion' | 'crowd' | 'fight' | 'infra_issue'
export interface Alert {
  id: number
  camera_id: string
  type: AlertType
  confidence: number
  location: { lat: number; lng: number; area: string }
  status: 'new' | 'acknowledged' | 'dispatched' | 'dismissed'
  evidence: 'none' | 'requested' | 'saved' | 'rejected' | 'expired'
  simulated: boolean
  details: { vehicles?: number; people?: number; est_speed_kmph?: number } | null
  note: string | null
  handled_by: Person | null
  evidence_in_memory: boolean
  created_at: string
  updated_at: string
}

export interface EvidenceRequest {
  id: number
  alert_id: number
  reason: string
  status: 'pending' | 'approved' | 'rejected' | 'expired'
  requested_by: Person
  decided_by: Person | null
  decided_at: string | null
  decision_note: string | null
  created_at: string
  alert: Alert | null
}

export interface Clip {
  id: number
  alert_id: number
  request_id: number
  sha256: string
  size_bytes: number
  frames: number
  created_at: string
  expires_at: string
  deleted_at: string | null
}

export interface Closure {
  id: number
  event_id: string
  alert_id: number | null
  area: string
  reason: string
  until: string | null
  diversion: string | null
  status: 'active' | 'reopened'
  bridge_status: 'pending' | 'sent' | 'failed'
  created_at: string
  reopened_at: string | null
}

export interface BridgeMessage {
  id: number
  kind: 'event' | 'stats'
  ref: string
  payload: Record<string, unknown>
  status_code: number | null
  ok: boolean
  error: string | null
  created_at: string
}

export interface AuditEntry {
  id: number
  at: string
  actor_name: string | null
  actor_role: string | null
  action: string
  entity: string | null
  details: Record<string, unknown> | null
  ip: string | null
  hash: string
}

export const time = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'

export const ALERT_LABEL: Record<AlertType, string> = {
  accident: 'Possible accident',
  congestion: 'Congestion',
  crowd: 'Crowd',
  fight: 'Fight (experimental)',
  infra_issue: 'Infrastructure issue',
}
export const ALERT_TONE: Record<AlertType, string> = {
  accident: 'bg-alert-red',
  fight: 'bg-alert-red',
  congestion: 'bg-alert-amber',
  crowd: 'bg-alert-amber',
  infra_issue: 'bg-primary',
}
