import { useEffect } from 'react'
import { Stack, useRouter } from 'expo-router'
import { StatusBar } from 'expo-status-bar'
import { SafeAreaProvider } from 'react-native-safe-area-context'
import { ToastProvider, useToast } from '../src/components/feedback'
import { I18nProvider, useI18n } from '../src/i18n'
import { Notifications } from '../src/lib/push'
import { AuthProvider } from '../src/store/auth'
import { ReportProvider } from '../src/store/report'
import { colors } from '../src/theme'

function Providers() {
  const { t } = useI18n()
  const toast = useToast()
  const router = useRouter()

  // Tapping a push notification opens the complaint it is about (docs/API.md §10.2).
  useEffect(() => {
    if (!Notifications) return // web, or Expo Go on Android (no remote push there)
    const open = (response: { notification: { request: { content: { data?: Record<string, unknown> | null } } } }) => {
      // data values are always strings. Types: complaint_status, feedback_request, announcement.
      const data = response.notification.request.content.data ?? {}
      const id = data.complaint_id
      if (data.type === 'announcement') router.push('/announcements')
      else if (typeof id === 'string' && /^\d+$/.test(id)) router.push({ pathname: '/complaint/[id]', params: { id } })
    }
    // the app was closed and opened by tapping a notification
    const last = Notifications.getLastNotificationResponse()
    if (last) {
      open(last)
      Notifications.clearLastNotificationResponse()
    }
    const subscription = Notifications.addNotificationResponseReceivedListener(open)
    return () => subscription.remove()
  }, [router])

  return (
    <AuthProvider onSessionExpired={() => toast.show(t('common.sessionExpired'), 'warning')}>
      <ReportProvider>
        <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg }, animation: 'fade_from_bottom' }} />
      </ReportProvider>
    </AuthProvider>
  )
}

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <I18nProvider>
        <ToastProvider>
          <StatusBar style="dark" />
          <Providers />
        </ToastProvider>
      </I18nProvider>
    </SafeAreaProvider>
  )
}
