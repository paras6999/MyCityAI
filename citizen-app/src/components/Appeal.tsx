import { useState } from 'react'
import { View } from 'react-native'
import { ApiError } from '../api/client'
import { complaintsApi } from '../api/complaints'
import type { Complaint } from '../api/types'
import { useI18n } from '../i18n'
import { errorMessage } from '../lib/domain'
import { formatDate } from '../lib/format'
import { colors, spacing } from '../theme'
import { useToast } from './feedback'
import { Banner, Button, Card, Input, SectionHeader, Text } from './ui'

/**
 * Appeal a rejection (docs/API.md §5.7, RTS Act 2015 s.9). The first appeal goes to the head of
 * the department, a second one (after the first is not accepted) to the Chief Officer. The
 * server says until when an appeal is possible (`appeal_until`) and how the last one ended.
 */
export function AppealCard({ complaint, rejectionNote, onUpdated }: {
  complaint: Complaint
  rejectionNote?: string | null
  onUpdated: () => void
}) {
  const { t, language } = useI18n()
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const appeal = complaint.appeal
  const second = appeal?.status === 'rejected' && (appeal.level ?? 1) === 1

  if (complaint.status === 'appealed' && appeal) {
    return (
      <View>
        <SectionHeader title={t('appeal.pendingTitle')} />
        <Card style={{ gap: spacing.sm, borderColor: colors.warning }}>
          <Text variant="small">{t((appeal.level ?? 1) === 2 ? 'appeal.pendingBodySecond' : 'appeal.pendingBody')}</Text>
          <Text variant="caption" color={colors.textMuted}>{t('appeal.yourReason')}</Text>
          <Text variant="small">{appeal.reason}</Text>
        </Card>
      </View>
    )
  }

  const decided = appeal && appeal.status !== 'pending' ? (
    <Banner tone={appeal.status === 'accepted' ? 'success' : 'neutral'} icon={appeal.status === 'accepted' ? 'check-circle-outline' : 'gavel'}>
      <Text variant="small">{t(appeal.status === 'accepted' ? 'appeal.accepted' : 'appeal.rejected')}</Text>
      {appeal.note ? <Text variant="caption" color={colors.textMuted}>{t('appeal.decisionNote', { note: appeal.note })}</Text> : null}
    </Banner>
  ) : null

  if (complaint.status !== 'rejected' || complaint.merged_into_id) {
    // an accepted appeal reopened the complaint: keep telling the citizen why it is open again
    return appeal?.status === 'accepted' ? decided : null
  }

  if (!complaint.appeal_until) {
    return (
      <View style={{ gap: spacing.sm }}>
        {decided}
        {!appeal ? <Text variant="caption" color={colors.textFaint}>{t('appeal.closed')}</Text> : null}
      </View>
    )
  }

  const send = async () => {
    const text = reason.trim()
    if (text.length < 5) return setReasonError(t('appeal.reasonShort'))
    setBusy(true)
    setError(null)
    try {
      await complaintsApi.appeal(complaint.id, text)
      toast.show(t('appeal.sent'), 'success')
      setOpen(false)
      setReason('')
      onUpdated()
    } catch (e) {
      const code = e instanceof ApiError ? e.code : null
      setError(
        code === 'APPEAL_WINDOW_CLOSED' ? t('appeal.closed')
        : code === 'ALREADY_APPEALED' || code === 'INVALID_STATUS_TRANSITION' ? t('appeal.already')
        : errorMessage(e, t),
      )
    } finally {
      setBusy(false)
    }
  }

  const until = formatDate(complaint.appeal_until, language)
  return (
    <View style={{ gap: spacing.sm }}>
      {decided}
      <SectionHeader title={t('appeal.title')} />
      <Card style={{ gap: spacing.md, borderColor: colors.accent }}>
        {rejectionNote && !second ? <Text variant="small" color={colors.textMuted}>{t('appeal.rejectedReason', { note: rejectionNote })}</Text> : null}
        <Text variant="small">{t(second ? 'appeal.bodySecond' : 'appeal.body', { date: until })}</Text>
        {open ? (
          <Input
            label={t('appeal.reasonLabel')}
            hint={t('appeal.reasonHint')}
            value={reason}
            multiline
            maxLength={500}
            error={reasonError}
            onChangeText={(value) => { setReason(value); setReasonError(null) }}
          />
        ) : null}
        {error ? <Banner tone="danger" icon="alert-circle-outline"><Text variant="small" color={colors.danger}>{error}</Text></Banner> : null}
        {open ? (
          <View style={{ gap: spacing.sm }}>
            <Button label={t('appeal.send')} icon="send" onPress={send} loading={busy} />
            <Button label={t('common.cancel')} variant="ghost" onPress={() => { setOpen(false); setReasonError(null) }} />
          </View>
        ) : (
          <Button label={t(second ? 'appeal.buttonSecond' : 'appeal.button')} variant="secondary" icon="gavel" onPress={() => setOpen(true)} />
        )}
      </Card>
    </View>
  )
}
