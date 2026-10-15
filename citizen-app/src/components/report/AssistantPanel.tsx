import { useState } from 'react'
import { Pressable, StyleSheet, View } from 'react-native'
import { analyzeComplaint, type AssistantResult, type MissingInfo } from '../../assistant/complaintAssistant'
import { useI18n } from '../../i18n'
import type { TranslationKey } from '../../i18n/en'
import { ISSUE_TYPES, PRIORITY_TONE, priorityKey, type IconName, type IssueType } from '../../lib/domain'
import { useReport } from '../../store/report'
import { colors, radius, spacing } from '../../theme'
import { Skeleton } from '../feedback'
import { Banner, Button, Card, Icon, Input, Pill, Text } from '../ui'

const MIN_CHARS = 10
const MISSING: Record<MissingInfo, { icon: IconName; key: TranslationKey }> = {
  location: { icon: 'map-marker-alert-outline', key: 'assistant.missingLocation' },
  photo: { icon: 'camera-outline', key: 'assistant.missingPhoto' },
  severity: { icon: 'text-box-plus-outline', key: 'assistant.missingSeverity' },
  landmark: { icon: 'sign-direction', key: 'assistant.missingLandmark' },
}
const ACTION: Record<AssistantResult['action'], TranslationKey> = {
  location: 'assistant.actionLocation',
  photo: 'assistant.actionPhoto',
  details: 'assistant.actionDetails',
  ready: 'assistant.actionReady',
}

/** "AI Complaint Assistant" under the description box. Suggestions are applied only when the citizen taps the button. */
export function AssistantPanel() {
  const { t } = useI18n()
  const { draft, update } = useReport()
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<AssistantResult | null>(null)
  const [category, setCategory] = useState<IssueType>('other')
  const [description, setDescription] = useState('')
  const [applied, setApplied] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const tooShort = draft.description.trim().length < MIN_CHARS

  const analyze = async () => {
    if (tooShort) return setError(t('assistant.tooShort'))
    setBusy(true)
    setError(null)
    setApplied(false)
    try {
      const next = await analyzeComplaint({
        text: draft.description,
        hasPhoto: !!draft.photo,
        hasLocation: !!draft.location,
        hasAddress: !!draft.location?.address.trim(),
      })
      setResult(next)
      setCategory(next.category)
      setDescription(next.improvedDescription)
    } catch {
      setError(t('common.errorBody'))
    } finally {
      setBusy(false)
    }
  }

  const apply = () => {
    // Priority is not applied: the backend AI sets it after submit (docs/API.md §5.2).
    update({ issueType: category, description, analysis: null, duplicateAcknowledged: false })
    setApplied(true)
  }

  return (
    <Card style={styles.card}>
      <View style={styles.row}>
        <View style={styles.badge}><Icon name="creation" size={16} color={colors.accent} /></View>
        <Text variant="h3" color={colors.accent}>{t('assistant.title')}</Text>
      </View>
      <Text variant="small" color={colors.textMuted}>{t('assistant.hint')}</Text>

      {error ? <Banner tone="warning" icon="information-outline"><Text variant="small" color={colors.warning}>{error}</Text></Banner> : null}

      <Button label={result ? t('assistant.reanalyze') : t('assistant.analyze')} icon="creation" variant="secondary" onPress={analyze} loading={busy} disabled={tooShort} />

      {busy ? (
        <View style={{ gap: spacing.sm }} accessibilityLiveRegion="polite">
          <Text variant="small" color={colors.accent}>{t('assistant.analyzing')}</Text>
          <Skeleton height={16} /><Skeleton width="70%" height={16} />
        </View>
      ) : null}

      {result && !busy ? (
        <View style={{ gap: spacing.lg }}>
          <View style={{ gap: spacing.sm }}>
            <Text variant="caption" color={colors.textMuted}>{t('assistant.category')}</Text>
            <View style={styles.chips}>
              {ISSUE_TYPES.map((issue) => {
                const selected = issue.type === category
                return (
                  <Pressable key={issue.type} accessibilityRole="radio" accessibilityState={{ selected }} onPress={() => { setCategory(issue.type); setApplied(false) }}
                    style={[styles.chip, selected && { backgroundColor: colors.accent, borderColor: colors.accent }]}>
                    <Text variant="caption" color={selected ? '#FFFFFF' : colors.text}>{t(`cat.${issue.type}`)}</Text>
                  </Pressable>
                )
              })}
            </View>
          </View>

          <View style={{ gap: spacing.xs }}>
            <Text variant="caption" color={colors.textMuted}>{t('assistant.priority')}</Text>
            <Pill label={t(priorityKey(result.priority))} tone={PRIORITY_TONE[result.priority]} />
            <Text variant="caption" color={colors.textFaint}>{t('assistant.priorityNote')}</Text>
          </View>

          <Input label={t('assistant.improved')} value={description} multiline maxLength={1000} hint={t('assistant.improvedEdit')}
            onChangeText={(v) => { setDescription(v); setApplied(false) }} />

          <View style={{ gap: spacing.sm }}>
            <Text variant="caption" color={colors.textMuted}>{t('assistant.missing')}</Text>
            {result.missing.length ? result.missing.map((m) => (
              <View key={m} style={styles.row}>
                <Icon name={MISSING[m].icon} size={18} color={colors.warning} />
                <Text variant="small" style={{ flex: 1 }}>{t(MISSING[m].key)}</Text>
              </View>
            )) : (
              <View style={styles.row}>
                <Icon name="check-circle-outline" size={18} color={colors.success} />
                <Text variant="small">{t('assistant.noneMissing')}</Text>
              </View>
            )}
          </View>

          <Banner tone="info" icon="lightbulb-on-outline">
            <Text variant="caption" color={colors.primaryDark} style={{ fontWeight: '700' }}>{t('assistant.action')}</Text>
            <Text variant="small" color={colors.primaryDark}>{t(ACTION[result.action])}</Text>
          </Banner>

          <Button label={applied ? t('assistant.applied') : t('assistant.use')} icon={applied ? 'check' : 'creation'} onPress={apply} disabled={applied || !description.trim()} />
        </View>
      ) : null}
    </Card>
  )
}

const styles = StyleSheet.create({
  card: { backgroundColor: colors.accentLight, borderColor: '#DDD6FE', gap: spacing.md },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  badge: { width: 28, height: 28, borderRadius: 14, backgroundColor: '#FFFFFF', alignItems: 'center', justifyContent: 'center' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: { paddingHorizontal: spacing.md, paddingVertical: 6, borderRadius: radius.pill, borderWidth: 1, borderColor: '#DDD6FE', backgroundColor: '#FFFFFF' },
})
