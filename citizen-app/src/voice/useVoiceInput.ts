import { useCallback, useEffect, useRef, useState } from 'react'
import type { Language } from '../api/types'

export type VoiceStatus = 'ready' | 'listening' | 'processing' | 'recognized' | 'denied' | 'failed' | 'unsupported'

// BCP-47 locales for the app languages.
const LOCALES: Record<Language, string> = { en: 'en-IN', hi: 'hi-IN', mr: 'mr-IN' }
const PROCESSING_TIMEOUT_MS = 8000

interface RecognitionModule {
  isRecognitionAvailable(): boolean
  requestPermissionsAsync(): Promise<{ granted: boolean }>
  start(options: { lang: string; interimResults: boolean; continuous: boolean }): void
  stop(): void
  abort(): void
  addListener(event: string, listener: (event: any) => void): { remove(): void }
}

/**
 * expo-speech-recognition has a native part that Expo Go does not include, so it is loaded lazily:
 * without it (Expo Go) the app keeps working and the voice sheet explains that voice is unavailable.
 * On web the same package uses the browser's Web Speech API.
 */
function loadModule(): RecognitionModule | null {
  try {
    return require('expo-speech-recognition').ExpoSpeechRecognitionModule as RecognitionModule
  } catch {
    return null
  }
}

/** Speech to text in the current app language. Nothing is sent to the app backend. */
export function useVoiceInput(language: Language) {
  const [status, setStatus] = useState<VoiceStatus>('ready')
  const [interim, setInterim] = useState('')
  const [transcript, setTranscript] = useState('')
  const transcriptRef = useRef('')
  const interimRef = useRef('')
  const aborting = useRef(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const clearTimer = () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
  }

  useEffect(() => {
    const mod = loadModule()
    if (!mod) return
    const finish = (text: string) => {
      clearTimer()
      transcriptRef.current = text
      setTranscript(text)
      setStatus(text ? 'recognized' : 'failed')
    }
    const subs = [
      mod.addListener('result', (event) => {
        const text: string = event?.results?.[0]?.transcript ?? ''
        interimRef.current = text
        setInterim(text)
        if (event?.isFinal && text) finish(text)
      }),
      mod.addListener('error', (event) => {
        if (aborting.current) return
        clearTimer()
        const code: string = event?.error ?? ''
        setStatus(code === 'not-allowed' || code === 'service-not-allowed' ? 'denied' : 'failed')
      }),
      mod.addListener('end', () => {
        if (aborting.current) return
        // No final result event arrived: use what was heard, if anything.
        setStatus((current) => {
          if (current !== 'listening' && current !== 'processing') return current
          const heard = transcriptRef.current || interimRef.current
          if (heard) {
            transcriptRef.current = heard
            setTranscript(heard)
            return 'recognized'
          }
          return 'failed'
        })
        clearTimer()
      }),
    ]
    return () => {
      subs.forEach((s) => s.remove())
      clearTimer()
      try {
        aborting.current = true
        mod.abort()
      } catch {
        // Already stopped.
      }
    }
  }, [])

  const start = useCallback(async () => {
    const mod = loadModule()
    if (!mod || !mod.isRecognitionAvailable()) return setStatus('unsupported')
    try {
      const permission = await mod.requestPermissionsAsync()
      if (!permission.granted) return setStatus('denied')
      aborting.current = false
      transcriptRef.current = ''
      interimRef.current = ''
      setTranscript('')
      setInterim('')
      mod.start({ lang: LOCALES[language], interimResults: true, continuous: false })
      setStatus('listening')
    } catch {
      setStatus('failed')
    }
  }, [language])

  const stop = useCallback(() => {
    const mod = loadModule()
    setStatus('processing')
    timer.current = setTimeout(() => setStatus((s) => (s === 'processing' ? 'failed' : s)), PROCESSING_TIMEOUT_MS)
    try {
      mod?.stop()
    } catch {
      setStatus('failed')
    }
  }, [])

  const reset = useCallback(() => {
    aborting.current = true
    clearTimer()
    try {
      loadModule()?.abort()
    } catch {
      // Not running.
    }
    transcriptRef.current = ''
    interimRef.current = ''
    setTranscript('')
    setInterim('')
    setStatus('ready')
  }, [])

  return { status, interim, transcript, start, stop, reset }
}
