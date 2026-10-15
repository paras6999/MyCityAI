import { useEffect, useRef } from 'react'
import { ActivityIndicator, Animated, Easing, Linking, Platform, StyleSheet, View } from 'react-native'
import { useI18n } from '../i18n'
import type { IconName } from '../lib/domain'
import { useVoiceInput } from '../voice/useVoiceInput'
import { colors, radius, spacing } from '../theme'
import { Dialog } from './Dialog'
import { Banner, Button, Icon, Text } from './ui'

const BARS = [0.5, 0.9, 0.6, 1, 0.7, 0.85, 0.55]

/** Animated bars while the microphone is open. */
function Waveform() {
  const values = useRef(BARS.map(() => new Animated.Value(0.3))).current
  useEffect(() => {
    const loops = values.map((v, i) =>
      Animated.loop(
        Animated.sequence([
          Animated.timing(v, { toValue: BARS[i], duration: 350 + i * 40, easing: Easing.inOut(Easing.ease), useNativeDriver: false }),
          Animated.timing(v, { toValue: 0.25, duration: 350 + i * 40, easing: Easing.inOut(Easing.ease), useNativeDriver: false }),
        ]),
      ),
    )
    loops.forEach((l) => l.start())
    return () => loops.forEach((l) => l.stop())
  }, [values])
  return (
    <View style={styles.wave} accessibilityElementsHidden>
      {values.map((v, i) => (
        <Animated.View key={i} style={[styles.bar, { height: v.interpolate({ inputRange: [0, 1], outputRange: [6, 44] }) }]} />
      ))}
    </View>
  )
}

/**
 * Voice activation: tap the mic, speak, see what was recognized, then hand the text to the normal
 * Report flow with `onUse`. Speech recognition only; no reply is spoken and nothing is sent to the backend.
 */
export function VoiceSheet({ visible, onClose, onUse }: { visible: boolean; onClose: () => void; onUse: (text: string) => void }) {
  const { t, language } = useI18n()
  const { status, interim, transcript, start, stop, reset } = useVoiceInput(language)

  // Opening the sheet starts listening straight away (the tap on the mic is the user's action).
  useEffect(() => {
    if (visible) void start()
    else reset()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible])

  const icon: IconName = status === 'listening' ? 'microphone' : status === 'recognized' ? 'check' : status === 'denied' || status === 'failed' || status === 'unsupported' ? 'microphone-off' : 'microphone-outline'
  const bubble =
    status === 'listening' ? { bg: colors.danger, fg: '#FFFFFF' }
    : status === 'recognized' ? { bg: colors.success, fg: '#FFFFFF' }
    : status === 'denied' || status === 'failed' || status === 'unsupported' ? { bg: colors.warningBg, fg: colors.warning }
    : { bg: colors.primaryLight, fg: colors.primary }

  const close = () => {
    reset()
    onClose()
  }

  return (
    <Dialog visible={visible} title={t('voice.title')} onClose={close}>
      <View style={styles.center} accessibilityLiveRegion="polite">
        <View style={[styles.mic, { backgroundColor: bubble.bg }]}>
          {status === 'processing' ? <ActivityIndicator color={colors.primary} /> : <Icon name={icon} size={36} color={bubble.fg} />}
        </View>

        {status === 'ready' ? <Text color={colors.textMuted} style={styles.text}>{t('voice.ready')}</Text> : null}

        {status === 'listening' ? (
          <>
            <Text variant="h3" color={colors.danger}>{t('voice.listening')}</Text>
            <Waveform />
            <Text color={interim ? colors.text : colors.textFaint} style={styles.text}>{interim ? `“${interim}”` : t('voice.speakNow')}</Text>
          </>
        ) : null}

        {status === 'processing' ? <Text variant="h3">{t('voice.processing')}</Text> : null}

        {status === 'recognized' ? (
          <>
            <Text variant="small" color={colors.textMuted}>{t('voice.youSaid')}</Text>
            <Text variant="h3" style={styles.text}>{`“${transcript}”`}</Text>
          </>
        ) : null}
      </View>

      {status === 'denied' ? (
        <Banner tone="warning" icon="microphone-off">
          <Text variant="small" color={colors.warning}>{t('voice.denied')}</Text>
        </Banner>
      ) : null}
      {status === 'failed' ? (
        <Banner tone="warning" icon="alert-circle-outline">
          <Text variant="small" color={colors.warning}>{t('voice.failed')}</Text>
        </Banner>
      ) : null}
      {status === 'unsupported' ? (
        <Banner tone="info" icon="information-outline">
          <Text variant="small" color={colors.primaryDark}>{t('voice.unsupported')}</Text>
        </Banner>
      ) : null}

      <View style={{ gap: spacing.sm, marginTop: spacing.sm }}>
        {status === 'ready' ? <Button label={t('voice.start')} icon="microphone" onPress={start} /> : null}
        {status === 'listening' ? <Button label={t('voice.stop')} icon="stop" variant="danger" onPress={stop} /> : null}
        {status === 'recognized' ? <Button label={t('voice.use')} icon="arrow-right" onPress={() => onUse(transcript)} /> : null}
        {status === 'denied' && Platform.OS !== 'web' ? <Button label={t('voice.openSettings')} variant="secondary" onPress={() => Linking.openSettings()} /> : null}
        {status === 'recognized' || status === 'denied' || status === 'failed' ? (
          <Button label={t('voice.tryAgain')} icon="refresh" variant={status === 'recognized' ? 'secondary' : 'primary'} onPress={start} />
        ) : null}
        <Button label={t('common.close')} variant="ghost" onPress={close} />
      </View>
    </Dialog>
  )
}

const styles = StyleSheet.create({
  center: { alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md },
  mic: { width: 84, height: 84, borderRadius: 42, alignItems: 'center', justifyContent: 'center' },
  text: { textAlign: 'center' },
  wave: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, height: 48 },
  bar: { width: 5, borderRadius: radius.pill, backgroundColor: colors.danger },
})
