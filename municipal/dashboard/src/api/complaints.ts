import { shrinkImage } from '../lib/shrinkImage'
import { api, API_URL } from './client'
import type {
  Category,
  Complaint,
  ComplaintUpdate,
  Department,
  ListResponse,
  Page,
  PriorityLevel,
  ProofResponse,
  Status,
  TimelineEvent,
  User,
} from './types'

/** Query parameters of GET /staff/complaints (API.md §6.2). */
export interface ComplaintFilters {
  status?: Status
  category?: Category
  department?: Department
  ward_id?: number
  priority_level?: PriorityLevel
  escalation_level?: number
  /** Escalation inbox: open and above officer level. */
  escalated?: boolean
  /** Reminded by the head of department / chief officer and not acted on yet. */
  reminded?: boolean
  /** Appeals, random checks and re-reported rejections to decide. */
  review?: 'pending'
  /** Ward reps' shared inbox: has any rep acted on it yet? */
  handled?: boolean
  sla?: 'overdue' | 'due_soon'
  /** Only complaints still to be finished (not closed / rejected / merged). */
  open?: boolean
  /** 'me' = assigned to the signed-in officer; 'unassigned' = nobody took it yet. */
  assigned?: 'me' | 'unassigned'
  q?: string
  sort?: 'priority' | 'created_at' | 'sla_due_at'
  page?: number
  page_size?: number
}

export async function listComplaints(filters: ComplaintFilters): Promise<Page<Complaint>> {
  const { data } = await api.get<Page<Complaint>>('/staff/complaints', { params: filters })
  return data
}

export async function getComplaint(id: number): Promise<Complaint> {
  const { data } = await api.get<Complaint>(`/staff/complaints/${id}`)
  return data
}

export async function getTimeline(id: number): Promise<TimelineEvent[]> {
  const { data } = await api.get<ListResponse<TimelineEvent>>(`/staff/complaints/${id}/timeline`)
  return data.items
}

export async function getDuplicates(id: number): Promise<Complaint[]> {
  const { data } = await api.get<ListResponse<Complaint>>(`/staff/complaints/${id}/duplicates`)
  return data.items
}

export async function updateComplaint(id: number, body: ComplaintUpdate): Promise<Complaint> {
  const { data } = await api.patch<Complaint>(`/staff/complaints/${id}`, body)
  return data
}

/** Where and when the after-photo was taken (API.md §5.6 live photo rules). */
export interface CaptureInfo {
  lat?: number
  lng?: number
  accuracyM?: number
  capturedAt?: string
}

export async function uploadProof(
  id: number,
  photo: File,
  note: string,
  capture: CaptureInfo,
): Promise<ProofResponse> {
  const form = new FormData()
  form.append('after_photo', await shrinkImage(photo))
  if (note) form.append('note', note)
  if (capture.lat !== undefined && capture.lng !== undefined) {
    form.append('lat', String(capture.lat))
    form.append('lng', String(capture.lng))
  }
  if (capture.accuracyM !== undefined) form.append('location_accuracy_m', String(capture.accuracyM))
  if (capture.capturedAt) form.append('captured_at', capture.capturedAt)
  // photo upload on a phone connection: allow 2 minutes instead of the usual 15 s
  const { data } = await api.post<ProofResponse>(`/staff/complaints/${id}/proof`, form, { timeout: 120_000 })
  return data
}

export async function addComment(id: number, note: string): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/staff/complaints/${id}/comments`, { note })
  return data
}

/** Officer → head of department, or head → chief officer (API.md §6.6). */
export async function escalateComplaint(id: number, reason: string): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/staff/complaints/${id}/escalate`, { reason })
  return data
}

/** Ward rep / mayor nudges the department (max one per hour). */
export async function remindDepartment(id: number, note: string): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/staff/complaints/${id}/remind`, {
    note: note || null,
  })
  return data
}

/** Ward rep / mayor: keep the rejection or reopen the complaint (API.md §6.13). */
export async function decideReview(
  id: number,
  decision: 'upheld' | 'overturned',
  note: string,
): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/staff/complaints/${id}/review`, { decision, note })
  return data
}

/** Put a complaint reported near a ward line into the right ward (API.md §6.14). */
export async function moveComplaintWard(id: number, wardId: number, note: string): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/staff/complaints/${id}/ward`, { ward_id: wardId, note })
  return data
}

/** Stop a citizen filing new complaints (repeated false reports). */
export async function blockCitizen(userId: number, reason: string): Promise<User> {
  const { data } = await api.post<User>(`/staff/citizens/${userId}/block`, { reason })
  return data
}

export async function unblockCitizen(userId: number): Promise<User> {
  const { data } = await api.post<User>(`/staff/citizens/${userId}/unblock`)
  return data
}

export async function listOfficers(department: Department): Promise<User[]> {
  const { data } = await api.get<ListResponse<User>>('/staff/users', {
    params: { department, role: 'officer' },
  })
  return data.items
}

/** Head of department / admin: mark an officer on leave or back (API.md §6.7). */
export async function setOfficerAvailable(userId: number, available: boolean): Promise<User> {
  const { data } = await api.patch<User>(`/staff/users/${userId}`, { available })
  return data
}

/** Head of department / admin: accept the proof or send it back for rework (API.md §6.5a). */
export async function reviewProof(
  id: number,
  decision: 'accept' | 'send_back',
  note?: string,
): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/staff/complaints/${id}/proof-review`, {
    decision,
    note: note || null,
  })
  return data
}

/** photo_url from the API is a server path like /media/...; images need the full origin. */
export function mediaUrl(path: string | null): string | null {
  if (!path) return null
  return new URL(path, API_URL).toString()
}
