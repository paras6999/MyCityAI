import { lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import type { StaffRole } from './api/types'
import { RequireRole } from './auth/RequireRole'
import { homePathFor } from './auth/roles'
import { useAuth } from './auth/useAuth'
import { FullPageSpinner } from './components/FullPageSpinner'
import { AiSuggestions } from './components/AiSuggestions'
import { LeaveRequestsCard } from './components/LeaveRequestsCard'
import { MyLeaveCard } from './components/MyLeaveCard'
import { OfficersCard } from './components/OfficersCard'
import { RoadSuggestions } from './components/RoadSuggestions'
import { DashboardLayout } from './layouts/DashboardLayout'
import { AnnouncementsPage } from './pages/AnnouncementsPage'
import { AuditLogPage } from './pages/AuditLogPage'
import { CommissionerPage } from './pages/CommissionerPage'
import { ComplaintQueuePage } from './pages/ComplaintQueuePage'
import { DepartmentsPage } from './pages/DepartmentsPage'
import { LoginPage } from './pages/LoginPage'
import { OverviewPage } from './pages/OverviewPage'
import { PrivacyPage } from './pages/PrivacyPage'
import { PublicStatsPage } from './pages/PublicStatsPage'
import { RtsRegisterPage } from './pages/RtsRegisterPage'
import { UtilitiesPage } from './pages/UtilitiesPage'

// The detail page pulls in the map library, so it is loaded only when opened.
const ComplaintDetailPage = lazy(() =>
  import('./pages/ComplaintDetailPage').then((m) => ({ default: m.ComplaintDetailPage })),
)
const InsightsPage = lazy(() =>
  import('./pages/InsightsPage').then((m) => ({ default: m.InsightsPage })),
)
const WardsPage = lazy(() => import('./pages/WardsPage').then((m) => ({ default: m.WardsPage })))

// Escalation inbox: open complaints above officer level (the mayor's list: level 2 only).
// Sorted by deadline unless the user picks another order (the sort must not be fixed).
const ESCALATED = { escalated: true } as const
// Appeals, random checks and re-reported rejections (API.md §6.13), oldest request first.
const REVIEWS = { review: 'pending' } as const

function HomeRedirect() {
  const { user, loading } = useAuth()
  if (loading) return <FullPageSpinner />
  return <Navigate to={user ? homePathFor(user.role) : '/login'} replace />
}

function RoleSection({ role }: { role: StaffRole }) {
  return (
    <RequireRole roles={[role]}>
      <DashboardLayout role={role} />
    </RequireRole>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/stats" element={<PublicStatsPage />} />
      <Route path="/privacy" element={<PrivacyPage />} />

      <Route path="/officer" element={<RoleSection role="officer" />}>
        <Route
          index
          element={
            <ComplaintQueuePage
              titleKey="nav.myComplaints"
              detailBase="/officer/complaints"
              openByDefault
              header={
                <>
                  <MyLeaveCard />
                  <AiSuggestions />
                  <RoadSuggestions />
                </>
              }
            />
          }
        />
        <Route path="complaints/:id" element={<ComplaintDetailPage backTo="/officer" />} />
        <Route
          path="escalations"
          element={
            <ComplaintQueuePage
              titleKey="nav.escalations"
              subtitleKey="queue.escalationsOfficer"
              detailBase="/officer/complaints"
              fixed={ESCALATED}
              defaultSort="sla_due_at"
            />
          }
        />
        <Route path="performance" element={<OverviewPage role="officer" />} />
        <Route path="utilities" element={<UtilitiesPage />} />
        <Route path="announcements" element={<AnnouncementsPage />} />
      </Route>

      <Route path="/head" element={<RoleSection role="dept_head" />}>
        <Route
          index
          element={
            <ComplaintQueuePage
              titleKey="nav.departmentQueue"
              detailBase="/head/complaints"
              openByDefault
              header={
                <>
                  <LeaveRequestsCard />
                  <OfficersCard />
                  <AiSuggestions />
                  <RoadSuggestions />
                </>
              }
            />
          }
        />
        <Route path="complaints/:id" element={<ComplaintDetailPage backTo="/head" />} />
        <Route
          path="escalations"
          element={
            <ComplaintQueuePage
              titleKey="nav.escalationInbox"
              subtitleKey="queue.escalationsHead"
              detailBase="/head/complaints"
              fixed={ESCALATED}
              defaultSort="sla_due_at"
            />
          }
        />
        <Route
          path="reviews"
          element={
            <ComplaintQueuePage
              titleKey="nav.reviews"
              subtitleKey="queue.reviews"
              detailBase="/head/complaints"
              fixed={REVIEWS}
              defaultSort="created_at"
            />
          }
        />
        <Route path="performance" element={<OverviewPage role="dept_head" />} />
        <Route path="utilities" element={<UtilitiesPage />} />
        <Route path="announcements" element={<AnnouncementsPage />} />
        <Route path="insights" element={<InsightsPage base="/head" />} />
        <Route path="rts" element={<RtsRegisterPage />} />
      </Route>

      <Route path="/ward" element={<RoleSection role="ward_rep" />}>
        <Route index element={<OverviewPage role="ward_rep" />} />
        <Route
          path="escalations"
          element={
            <ComplaintQueuePage
              titleKey="nav.escalations"
              subtitleKey="queue.escalationsWatch"
              detailBase="/ward/complaints"
              fixed={ESCALATED}
              defaultSort="sla_due_at"
            />
          }
        />
        <Route path="utilities" element={<UtilitiesPage />} />
        <Route
          path="complaints"
          element={<ComplaintQueuePage titleKey="nav.allComplaints" detailBase="/ward/complaints" />}
        />
        <Route path="complaints/:id" element={<ComplaintDetailPage backTo="/ward/complaints" />} />
        <Route path="insights" element={<InsightsPage base="/ward" />} />
        <Route path="announcements" element={<AnnouncementsPage />} />
      </Route>

      <Route path="/mayor" element={<RoleSection role="mayor" />}>
        <Route index element={<OverviewPage role="mayor" />} />
        <Route path="wards" element={<WardsPage />} />
        <Route path="departments" element={<DepartmentsPage />} />
        <Route path="utilities" element={<UtilitiesPage />} />
        <Route
          path="escalations"
          element={
            <ComplaintQueuePage
              titleKey="nav.finalEscalations"
              subtitleKey="queue.escalationsWatchCity"
              detailBase="/mayor/complaints"
              fixed={{ ...ESCALATED, escalation_level: 2 }}
              defaultSort="sla_due_at"
              wardFilter
            />
          }
        />
        <Route
          path="complaints"
          element={
            <ComplaintQueuePage titleKey="nav.allComplaints" detailBase="/mayor/complaints" wardFilter />
          }
        />
        <Route path="complaints/:id" element={<ComplaintDetailPage backTo="/mayor/complaints" />} />
        <Route path="insights" element={<InsightsPage base="/mayor" />} />
        <Route path="announcements" element={<AnnouncementsPage />} />
      </Route>

      <Route path="/admin" element={<RoleSection role="admin" />}>
        <Route index element={<CommissionerPage />} />
        <Route path="wards" element={<WardsPage base="/admin" />} />
        <Route path="departments" element={<DepartmentsPage />} />
        <Route
          path="escalations"
          element={
            <ComplaintQueuePage
              titleKey="nav.finalEscalations"
              subtitleKey="queue.escalationsChief"
              detailBase="/admin/complaints"
              fixed={{ ...ESCALATED, escalation_level: 2 }}
              defaultSort="sla_due_at"
              wardFilter
            />
          }
        />
        <Route
          path="reviews"
          element={
            <ComplaintQueuePage
              titleKey="nav.reviews"
              subtitleKey="queue.reviews"
              detailBase="/admin/complaints"
              fixed={REVIEWS}
              defaultSort="created_at"
              wardFilter
            />
          }
        />
        <Route
          path="complaints"
          element={
            <ComplaintQueuePage
              titleKey="nav.allComplaints"
              detailBase="/admin/complaints"
              wardFilter
              header={<RoadSuggestions />}
            />
          }
        />
        <Route path="complaints/:id" element={<ComplaintDetailPage backTo="/admin/complaints" />} />
        <Route path="insights" element={<InsightsPage base="/admin" />} />
        <Route path="audit" element={<AuditLogPage />} />
        <Route path="rts" element={<RtsRegisterPage />} />
      </Route>

      <Route path="/audit" element={<RoleSection role="auditor" />}>
        <Route index element={<AuditLogPage />} />
        <Route
          path="complaints"
          element={<ComplaintQueuePage titleKey="nav.allComplaints" detailBase="/audit/complaints" wardFilter />}
        />
        <Route path="complaints/:id" element={<ComplaintDetailPage backTo="/audit/complaints" />} />
        <Route path="departments" element={<DepartmentsPage />} />
        <Route path="wards" element={<WardsPage base="/audit" />} />
        <Route path="rts" element={<RtsRegisterPage />} />
      </Route>

      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  )
}
