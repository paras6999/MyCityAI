import {
  Activity,
  AlertTriangle,
  BarChart3,
  Building,
  ClipboardList,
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

// Sidebar items per role, from docs/Design.md §8.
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
  ward_rep: [
    { key: 'wardOverview', icon: Home, path: '/ward', end: true },
    { key: 'escalations', icon: AlertTriangle, path: '/ward/escalations' },
    { key: 'reviews', icon: Scale, path: '/ward/reviews' },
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
    { key: 'reviews', icon: Scale, path: '/mayor/reviews' },
    { key: 'allComplaints', icon: ClipboardList, path: '/mayor/complaints' },
    { key: 'infraInsights', icon: Sparkles, path: '/mayor/insights' },
    { key: 'cityAnnouncement', icon: Megaphone, path: '/mayor/announcements' },
  ],
  // Admin = the municipal commissioner's office: city-wide view (same scope as the mayor).
  admin: [
    { key: 'commissionerView', icon: Gauge, path: '/admin', end: true },
    { key: 'wardHeatmap', icon: Map, path: '/admin/wards' },
    { key: 'departments', icon: Building, path: '/admin/departments' },
    { key: 'finalEscalations', icon: AlertTriangle, path: '/admin/escalations' },
    { key: 'allComplaints', icon: ClipboardList, path: '/admin/complaints' },
    { key: 'infraInsights', icon: Sparkles, path: '/admin/insights' },
    { key: 'users', icon: Users },
    { key: 'slaSettings', icon: Settings },
  ],
}
