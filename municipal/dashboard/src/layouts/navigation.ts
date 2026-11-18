import {
  Activity,
  AlertTriangle,
  BarChart3,
  Building,
  ClipboardCheck,
  ClipboardList,
  FileSearch,
  Gauge,
  Home,
  Map,
  Megaphone,
  Scale,
  Settings,
  Sparkles,
  Users,
  type LucideIcon,
} from 'lucide-react'

import type { StaffRole } from '../api/types'

export interface NavItem {
  /** i18n key under `nav.` */
  key: string
  icon: LucideIcon
  /** Undefined = not built yet (shown as "Soon"). */
  path?: string
  /** Only highlight on the exact path (for role home pages that have sub-pages). */
  end?: boolean
}

// Sidebar items per role, from docs/Design.md §8. The administration (officer → head of
// department → commissioner / chief officer) acts on complaints; elected members (ward rep,
// mayor) watch and follow up only.
export const NAVIGATION: Record<StaffRole, NavItem[]> = {
  officer: [
    { key: 'myComplaints', icon: ClipboardList, path: '/officer', end: true },
    { key: 'mapView', icon: Map },
    { key: 'utilities', icon: Activity, path: '/officer/utilities' },
    { key: 'announcements', icon: Megaphone, path: '/officer/announcements' },
    { key: 'escalations', icon: AlertTriangle, path: '/officer/escalations' },
    { key: 'performance', icon: BarChart3, path: '/officer/performance' },
    { key: 'infraInsights', icon: Sparkles },
  ],
  dept_head: [
    { key: 'departmentQueue', icon: ClipboardList, path: '/head', end: true },
    { key: 'escalationInbox', icon: AlertTriangle, path: '/head/escalations' },
    { key: 'reviews', icon: Scale, path: '/head/reviews' },
    { key: 'performance', icon: BarChart3, path: '/head/performance' },
    { key: 'rtsRegister', icon: ClipboardCheck, path: '/head/rts' },
    { key: 'utilities', icon: Activity, path: '/head/utilities' },
    { key: 'announcements', icon: Megaphone, path: '/head/announcements' },
    { key: 'infraInsights', icon: Sparkles, path: '/head/insights' },
  ],
  ward_rep: [
    { key: 'wardOverview', icon: Home, path: '/ward', end: true },
    { key: 'escalations', icon: AlertTriangle, path: '/ward/escalations' },
    { key: 'allComplaints', icon: ClipboardList, path: '/ward/complaints' },
    { key: 'utilities', icon: Activity, path: '/ward/utilities' },
    { key: 'postAnnouncement', icon: Megaphone, path: '/ward/announcements' },
    { key: 'infraInsights', icon: Sparkles, path: '/ward/insights' },
  ],
  mayor: [
    { key: 'cityOverview', icon: Gauge, path: '/mayor', end: true },
    { key: 'wardHeatmap', icon: Map, path: '/mayor/wards' },
    { key: 'departments', icon: Building, path: '/mayor/departments' },
    { key: 'utilities', icon: Activity, path: '/mayor/utilities' },
    { key: 'finalEscalations', icon: AlertTriangle, path: '/mayor/escalations' },
    { key: 'allComplaints', icon: ClipboardList, path: '/mayor/complaints' },
    { key: 'infraInsights', icon: Sparkles, path: '/mayor/insights' },
    { key: 'cityAnnouncement', icon: Megaphone, path: '/mayor/announcements' },
  ],
  // Admin = the commissioner's / chief officer's office: top of the administration, city-wide.
  admin: [
    { key: 'commissionerView', icon: Gauge, path: '/admin', end: true },
    { key: 'wardHeatmap', icon: Map, path: '/admin/wards' },
    { key: 'departments', icon: Building, path: '/admin/departments' },
    { key: 'finalEscalations', icon: AlertTriangle, path: '/admin/escalations' },
    { key: 'reviews', icon: Scale, path: '/admin/reviews' },
    { key: 'allComplaints', icon: ClipboardList, path: '/admin/complaints' },
    { key: 'infraInsights', icon: Sparkles, path: '/admin/insights' },
    { key: 'rtsRegister', icon: ClipboardCheck, path: '/admin/rts' },
    { key: 'auditTrail', icon: FileSearch, path: '/admin/audit' },
    { key: 'users', icon: Users },
    { key: 'slaSettings', icon: Settings },
  ],
  // Local Fund Audit / internal audit: reads everything, changes nothing (API.md §6.15)
  auditor: [
    { key: 'auditTrail', icon: FileSearch, path: '/audit', end: true },
    { key: 'allComplaints', icon: ClipboardList, path: '/audit/complaints' },
    { key: 'rtsRegister', icon: ClipboardCheck, path: '/audit/rts' },
    { key: 'departments', icon: Building, path: '/audit/departments' },
    { key: 'wardHeatmap', icon: Map, path: '/audit/wards' },
  ],
}
