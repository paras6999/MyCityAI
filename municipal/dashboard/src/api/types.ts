// Types copied from docs/API.md. Keep names and values identical to the contract.

/** API.md §2.1 */
export type Role = 'citizen' | 'officer' | 'dept_head' | 'ward_rep' | 'mayor' | 'admin' | 'auditor'
export type StaffRole = Exclude<Role, 'citizen'>

/** API.md §2.2 */
export type Department =
  | 'water'
  | 'roads'
  | 'waste'
  | 'electricity'
  | 'drainage'
  | 'health'
  | 'other'

/** API.md §2.8 */
export type Language = 'en' | 'mr' | 'hi'

/** API.md §1 — every error response body */
export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details: unknown
  }
}

export interface HealthResponse {
  status: 'ok'
  version: string
  database: 'ok' | 'unavailable'
}

/** API.md §3.1 */
export interface User {
  id: number
  name: string | null
  phone: string | null
  role: Role
  department: Department | null
  ward_id: number | null
  language: Language
  created_at: string
  /** Staff list only, officers: false = on leave (skipped by auto-assignment) */
  available?: boolean | null
  /** Staff list only, officers: complaints still open with them */
  open_complaints?: number | null
  /** Staff list only, officers: last day of the approved leave covering today (API.md §6.18) */
  on_leave_until?: string | null
}

/** API.md §6.18 — officer leave, approved by the head of department */
export type LeaveStatus = 'pending' | 'approved' | 'rejected' | 'cancelled'

export interface LeaveRequest {
  id: number
  officer: { id: number; name: string | null }
  department: Department | null
  /** YYYY-MM-DD, inclusive */
  start_date: string
  end_date: string
  days: number
  reason: string
  status: LeaveStatus
  decided_by: { id: number; name: string | null } | null
  decided_at: string | null
  decision_note: string | null
  created_at: string
}

/** API.md §3.2 */
/** API.md §3.2 — official KMC 2025 prabhag ("Prabhag 12") */
export interface Ward {
  id: number
  number: number
  name: string
  /** First ward rep (older clients); see `reps` */
  rep_user_id: number | null
  /** Corporators: 4, ward 20 has 5 */
  seats?: number
  /** Localities in the ward (approximate) */
  areas?: string[]
  center?: { lat: number; lng: number } | null
  reps?: { id: number; name: string | null }[]
}

/** GET /wards/boundaries (GeoJSON, coordinates are [lng, lat]) */
export interface WardBoundaries {
  type: 'FeatureCollection'
  features: {
    type: 'Feature'
    properties: { number: number; name: string; seats: number; areas: string[]; center: [number, number] }
    geometry: { type: 'Polygon'; coordinates: [number, number][][] }
  }[]
}

/** GET /staff/summary/reps (API.md §6.14) */
export interface RepStats {
  user_id: number
  name: string | null
  ward_id: number | null
  actions: number
  reminders: number
  escalated_to_mayor: number
  reviews_decided: number
  escalations_answered: number
  avg_response_hours: number | null
}

/** API.md §4.2 */
export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: 'bearer'
  expires_in: number
  user: User
}

export interface ListResponse<T> {
  items: T[]
}

/** API.md §1 pagination */
export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

/** API.md §2.3 */
export const CATEGORIES = [
  'pothole',
  'road_damage',
  'garbage',
  'illegal_dumping',
  'water_leakage',
  'no_water_supply',
  'pipeline_burst',
  'contaminated_water',
  'streetlight',
  'power_outage',
  'drainage_overflow',
  'waterlogging',
  'fallen_tree',
  'stray_animals',
  'other',
] as const
export type Category = (typeof CATEGORIES)[number]

/** API.md §2.4 */
export const STATUSES = [
  'new',
  'merged',
  'assigned',
  'in_progress',
  'resolved',
  'closed',
  'reopened',
  'rejected',
  'appealed',
] as const
export type Status = (typeof STATUSES)[number]

/** API.md §2.5 */
export type PriorityLevel = 'low' | 'medium' | 'high' | 'critical'

/** API.md §3.3 */
export interface Location {
  lat: number
  lng: number
  address: string | null
  ward_id: number | null
}

/** One object found by the YOLO model; box = [x1, y1, x2, y2] as fractions of the photo. */
export interface Detection {
  label: Category
  confidence: number
  box: number[]
}

/** API.md §3.4 `ai` */
export interface AiInfo {
  category_confidence: number | null
  detected_objects: string[]
  summary: string | null
  severity: number | null
  sensitive_location: boolean
  /** 0-1 from the Utilities agent (adds up to +10 priority) */
  forecast_risk?: number
  model: 'yolo' | 'gemini' | 'clip' | 'keywords' | 'utilities' | null
  detections: Detection[]
  /** false = no AI saw a civic problem in the photo (document, selfie, screenshot, ...) */
  is_civic_issue?: boolean | null
  /** offline CLIP check, only when YOLO found nothing */
  scene?: { civic: boolean; civic_score: number; label: string } | null
}

/** API.md §5.6 — was the photo taken with the camera on the spot, just now? */
export interface PhotoCheck {
  live: boolean
  source: 'exif' | 'app' | 'none'
  captured_at: string | null
  accuracy_m: number | null
  distance_m: number | null
  problems: string[]
}

/** API.md §3.7 */
export interface Proof {
  after_photo_url: string | null
  note: string | null
  /** true = AI confirmed, false = AI says not fixed, null = AI could not check */
  ai_verified: boolean | null
  ai_confidence: number | null
  reason: string
  method: 'identical' | 'yolo' | 'gemini' | 'none'
  photo_check: PhotoCheck | null
  uploaded_at: string
  /** Head of department / admin check (API.md §6.5a) */
  review?: ProofReview | null
}

export interface ProofReview {
  decision: 'accept' | 'send_back'
  by_id: number
  by_name: string | null
  note: string | null
  at: string
}

/** API.md §3.8 */
export interface Feedback {
  action: 'confirm' | 'reopen' | 'auto_closed'
  rating: number | null
  comment: string | null
  created_at: string
}

/** API.md §6.5 */
export interface ProofResponse {
  complaint: Complaint
  verification: Pick<Proof, 'ai_verified' | 'ai_confidence' | 'reason' | 'method'> & {
    photo_check: PhotoCheck
  }
}

/** API.md §3.4 */
export interface Complaint {
  id: number
  code: string
  source: 'citizen_app' | 'police_bridge' | 'sensor' | 'staff'
  description: string | null
  category: Category
  department: Department
  location: Location
  photo_url: string | null
  photo_check: PhotoCheck | null
  status: Status
  priority_score: number
  priority_level: PriorityLevel
  ai: AiInfo | null
  duplicate_count: number
  merged_into_id: number | null
  assigned_to: { id: number; name: string | null } | null
  sla_hours: number
  sla_due_at: string
  escalation_level: number
  /** Set while a head of department / chief officer reminder waits for the officer (API.md §6.6) */
  last_reminded_at?: string | null
  proof: Proof | null
  feedback: Feedback | null
  resolved_at: string | null
  reporter: {
    id: number
    name: string | null
    phone_masked: string | null
    blocked?: boolean
  } | null
  /** Officer who rejected it (API.md §6.13) */
  rejected_by?: { id: number; name: string | null } | null
  review?: Review | null
  /** Appeal / random check / re-report waiting for the head of department or chief officer */
  review_pending?: boolean
  /** Only on GET /staff/complaints/{id} */
  reporter_trust?: ReporterTrust | null
  /** GPS point vs the ward lines (API.md §6.14) */
  ward_check?: { border_distance_m: number; near_border: boolean; moved: boolean } | null
  /** Road from the city's road map (API.md §6.16) */
  road?: { key: string; name: string | null } | null
  /** Ward reps share one inbox: the last rep who acted */
  rep_handled_by?: { id: number; name: string | null } | null
  rep_handled_at?: string | null
  created_at: string
  updated_at: string
}

/** API.md §6.13 — second look at a rejection */
export interface Review {
  reason: 'appeal' | 'audit' | 're_reported'
  /** 1 = first appeal / review (head of department), 2 = second appeal (Chief Officer) */
  level?: number
  appeal_reason: string | null
  related_code: string | null
  requested_at: string
  decision: 'upheld' | 'overturned' | null
  decided_at: string | null
  note: string | null
}

export interface ReporterTrust {
  score: number
  level: 'good' | 'watch' | 'low'
  confirmed_false: number
  resolved: number
}

/** GET /staff/summary/officers */
export interface OfficerStats {
  officer_id: number
  name: string | null
  department: Department
  resolved: number
  rejected: number
  appealed: number
  overturned: number
  pending_reviews: number
  rejection_rate: number
  overturn_rate: number
}

/** API.md §3.6 */
export interface TimelineEvent {
  id: number
  complaint_id: number
  type: string
  from_status: Status | null
  to_status: Status | null
  note: string | null
  actor: { id: number; name: string | null; role: Role } | null
  created_at: string
}

/** API.md §6.4 */
export interface ComplaintUpdate {
  status?: Status
  assigned_to_id?: number | null
  note?: string
  category?: Category
  department?: Department
}

/** API.md §3.9 */
export type AnnouncementPriority = 'emergency' | 'important' | 'general'

export interface Localized {
  en: string
  mr: string | null
  hi: string | null
}

export interface Announcement {
  id: number
  title: Localized
  message: Localized
  priority: AnnouncementPriority
  department: Department | null
  ward_ids: number[]
  city_wide: boolean
  author: { id: number; name: string | null; role: Role } | null
  source: 'staff' | 'police_bridge' | 'system'
  ai_drafted: boolean
  status: 'draft' | 'published'
  valid_from: string
  valid_until: string | null
  recurrence: { rule: 'daily' | 'weekly'; days: string[]; time: string } | null
  linked_categories: Category[]
  created_at: string
  published_at: string | null
}

/** Targeting shared by POST /announcements and /announcements/draft (API.md §7). */
export interface AnnouncementTarget {
  priority: AnnouncementPriority
  department?: Department | null
  ward_ids: number[]
  city_wide: boolean
  valid_until?: string | null
  linked_categories: Category[]
}

/** API.md §6.8 — GET /staff/summary */
export interface SummaryKpis {
  open: number
  due_soon: number
  overdue: number
  resolved_this_week: number
  avg_resolution_hours: number | null
  resolution_rate: number
  /** null for officers */
  escalated_to_me: number | null
  satisfaction_avg: number | null
  duplicates_merged: number
}

export interface DepartmentSummary {
  department: Department
  total: number
  open: number
  overdue: number
  resolved: number
  resolution_rate: number
  avg_resolution_hours: number | null
  sla_breaches: number
}

export interface WardSummary {
  ward_id: number
  number: number
  name: string
  lat: number | null
  lng: number | null
  total: number
  pending: number
  overdue: number
  escalated: number
  resolved: number
  resolution_rate: number
}

export interface CategoryCount {
  category: Category
  count: number
}

/** API.md §8 */
export interface PublicStats {
  period: string
  total_complaints: number
  resolved: number
  pending: number
  resolution_rate: number
  avg_resolution_hours: number | null
  satisfaction_avg: number | null
  ratings_count: number
  monthly: { month: string; received: number; resolved: number }[]
  by_department: {
    department: Department
    total: number
    resolution_rate: number
    avg_resolution_hours: number | null
  }[]
  top_wards: {
    ward_id: number
    number: number
    name: string
    resolved: number
    resolution_rate: number
  }[]
  generated_at: string
}

/** API.md §6.10 */
export type SensorKind = 'water_flow' | 'power_load'

export interface Sensor {
  id: number
  code: string
  name: string
  kind: SensorKind
  unit: string
  department: Department
  ward_id: number | null
  lat: number
  lng: number
  capacity: number
  last_value: number | null
  last_ts: string | null
  status: 'normal' | 'anomaly' | 'no_data'
  forecast_peak: number | null
  capacity_risk: number
}

export interface SensorDetail {
  sensor: Sensor
  readings: { ts: string; value: number; expected: number | null }[]
  forecast: { method: 'lstm' | 'seasonal'; points: { ts: string; value: number }[] }
}

/** API.md §6.9 */
export interface AiSuggestion {
  id: number
  type: 'anomaly' | 'announcement_draft' | 'auto_replies' | 'hotspot' | 'escalation_risk'
  title: string
  body: string
  department: Department | null
  ward_id: number | null
  ref: {
    sensor_id?: number
    ward_id?: number
    direction?: 'up' | 'down'
    deviation?: number
    since?: string
    complaint_id?: number
  }
  status: 'open' | 'dismissed' | 'actioned'
  created_at: string
  updated_at: string
}

/** API.md §6.12 — dashboard bell */
export interface StaffNotification {
  id: number
  type: 'reminder' | 'escalation' | 'appeal' | 'review' | 'assignment' | 'rework' | 'leave'
  complaint_id: number | null
  title: string
  body: string | null
  read_at: string | null
  created_at: string
}
