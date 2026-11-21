import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Maximize2, Minimize2, Siren, Wrench } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { api, API_URL, errorText, tokenStore, type Alert, type Camera } from '../api'
import { useAuth } from '../auth'

const ISSUES = [
  ['broken_signal', 'Broken signal'],
  ['waterlogging', 'Waterlogging'],
  ['fallen_tree', 'Fallen tree'],
  ['pothole', 'Pothole'],
  ['road_damage', 'Road damage'],
] as const

/** Live grid: MJPEG relayed from the backend's RAM, never recorded. Counts are refreshed every 3 s. */
export function LivePage() {
  const { data } = useQuery({
    queryKey: ['cameras'],
    queryFn: async () => (await api.get<{ items: Camera[] }>('/cameras')).data.items,
    refetchInterval: 3000,
  })
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">Live cameras</h1>
        <p className="mt-1 text-sm text-muted">
          Video is analysed in memory (vehicles and people counted by a pretrained model). No face recognition, no
          number-plate reading, nothing is recorded.
        </p>
      </div>
      <DemoUpload hasDemo={!!data?.some((c) => c.id === 'DEMO')} />
      <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
        {/* an uploaded test video first, so the examiner sees it straight away */}
        {[...(data ?? [])]
          .sort((a, b) => Number(b.id === 'DEMO') - Number(a.id === 'DEMO'))
          .map((cam) => (
            <CameraTile key={cam.id} cam={cam} />
          ))}
      </div>
      {data && data.length === 0 && <p className="text-muted">No cameras configured (CAMERAS in police/backend/.env).</p>}
    </div>
  )
}

/**
 * 'Test with your own video' (supervisor / admin): upload any traffic or accident clip; it is
 * analysed live like a camera ("DEMO") with the same models. Remove stops it and deletes the file.
 */
function DemoUpload({ hasDemo }: { hasDemo: boolean }) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [progress, setProgress] = useState<number | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  if (!(user?.role === 'supervisor' || user?.role === 'admin')) return null

  const refresh = () => queryClient.invalidateQueries({ queryKey: ['cameras'] })
  async function upload(file: File) {
    const form = new FormData()
    form.append('video', file)
    setMessage(null)
    setProgress(0)
    try {
      await api.post('/cameras/demo', form, {
        timeout: 10 * 60 * 1000,
        onUploadProgress: (e) => e.total && setProgress(Math.round((e.loaded / e.total) * 100)),
      })
      setMessage('Uploaded — the AI is analysing it below. Alerts appear in the Alerts page.')
      refresh()
    } catch (e) {
      setMessage(errorText(e))
    } finally {
      setProgress(null)
    }
  }
  async function remove() {
    try {
      await api.delete('/cameras/demo')
      setMessage('Demo video removed and deleted.')
      refresh()
    } catch (e) {
      setMessage(errorText(e))
    }
  }

  return (
    <section className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-primary/60 bg-surface p-4 text-sm">
      <div className="min-w-64 flex-1">
        <div className="font-semibold">Test with your own video</div>
        <div className="text-xs text-muted">
          Upload any traffic or accident clip (MP4, MOV, AVI, MKV, WebM; up to 80 MB). It runs through the same AI as
          the cameras. Its alerts are marked as a demo and never sent to the municipality.
        </div>
      </div>
      <label className="cursor-pointer rounded-md bg-primary px-3 py-1.5 text-xs font-semibold text-white">
        {progress !== null ? `Uploading ${progress}%` : 'Choose video'}
        <input
          type="file"
          accept="video/*"
          className="hidden"
          disabled={progress !== null}
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) void upload(file)
            e.target.value = ''
          }}
        />
      </label>
      {hasDemo && (
        <button type="button" onClick={remove} className="rounded-md bg-surface-2 px-3 py-1.5 text-xs">
          Remove demo video
        </button>
      )}
      {message && <div className="w-full text-xs text-muted">{message}</div>}
    </section>
  )
}

function CameraTile({ cam }: { cam: Camera }) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [message, setMessage] = useState<string | null>(null)
  const canSimulate = user?.role === 'supervisor' || user?.role === 'admin'
  // Full screen: the browser's own full screen where available, else a page overlay (iPhone Safari)
  const viewRef = useRef<HTMLDivElement>(null)
  const [full, setFull] = useState(false)
  const toggleFull = () => {
    if (full) {
      if (document.fullscreenElement) void document.exitFullscreen()
      setFull(false)
    } else {
      setFull(true)
      viewRef.current?.requestFullscreen?.().catch(() => undefined)
    }
  }
  useEffect(() => {
    if (!full) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setFull(false)
    const onChange = () => !document.fullscreenElement && setFull(false)
    window.addEventListener('keydown', onKey)
    document.addEventListener('fullscreenchange', onChange)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('fullscreenchange', onChange)
    }
  }, [full])
  const src =`${API_URL.replace(/\/api\/v1\/?$/, '')}${cam.stream_path}?token=${encodeURIComponent(tokenStore.get() ?? '')}`

  const simulate = useMutation({
    mutationFn: async (type: string) => (await api.post<Alert>('/alerts/simulate', { camera_id: cam.id, type })).data,
    onSuccess: (a) => {
      setMessage(`Drill alert #${a.id} raised`)
      queryClient.invalidateQueries({ queryKey: ['alerts'] })
    },
    onError: (e) => setMessage(errorText(e)),
  })
  const issue = useMutation({
    mutationFn: async (kind: string) => (await api.post('/infra-issues', { camera_id: cam.id, issue: kind })).data,
    onSuccess: (m: { ok: boolean; error: string | null }) =>
      setMessage(m.ok ? 'Sent to the municipality as a complaint' : `Not delivered: ${m.error}`),
    onError: (e) => setMessage(errorText(e)),
  })

  return (
    <section className="overflow-hidden rounded-xl border border-border bg-surface">
      <div
        ref={viewRef}
        className={full ? 'fixed inset-0 z-50 flex items-center justify-center bg-black' : 'relative aspect-video bg-black'}
        onDoubleClick={toggleFull}
      >
        {cam.online ? (
          <img src={src} alt={`Live view ${cam.name}`} className="h-full w-full object-contain" />
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-muted">Camera offline</div>
        )}
        <span className="absolute left-2 top-8 rounded bg-norec-bg px-1.5 py-0.5 text-[10px] font-semibold text-norec">
          LIVE · NOT RECORDED
        </span>
        {full && (
          <span className="absolute bottom-3 left-3 rounded bg-black/60 px-2 py-1 text-xs text-white">
            {cam.name} · {cam.vehicles ?? '—'} vehicles · {cam.people ?? '—'} people
          </span>
        )}
        <button
          type="button"
          onClick={toggleFull}
          aria-label={full ? 'Exit full screen' : 'Full screen'}
          title={full ? 'Exit full screen (Esc)' : 'Full screen'}
          className="absolute bottom-2 right-2 rounded-md bg-black/60 p-1.5 text-white hover:bg-black/80"
        >
          {full ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
        </button>
      </div>
      <div className="space-y-2 p-3 text-sm">
        <div className="flex items-center justify-between gap-2">
          <div>
            <div className="font-semibold">{cam.name}</div>
            <div className="text-xs text-muted">{cam.id}</div>
          </div>
          <div className="text-right text-xs text-muted">
            <div>
              {cam.vehicles ?? '—'} vehicles · {cam.people ?? '—'} people
            </div>
            <div>{cam.est_speed_kmph != null ? `~${cam.est_speed_kmph} km/h (estimate)` : ''}</div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canSimulate && (
            <select
              aria-label="Raise a drill alert"
              value=""
              onChange={(e) => e.target.value && simulate.mutate(e.target.value)}
              className="rounded-md border border-border bg-surface-2 px-2 py-1 text-xs"
            >
              <option value="">Drill alert…</option>
              <option value="accident">Accident</option>
              <option value="congestion">Congestion</option>
              <option value="crowd">Crowd</option>
            </select>
          )}
          <select
            aria-label="Report a road problem to the municipality"
            value=""
            onChange={(e) => e.target.value && issue.mutate(e.target.value)}
            className="rounded-md border border-border bg-surface-2 px-2 py-1 text-xs"
          >
            <option value="">Report to municipality…</option>
            {ISSUES.map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
          {canSimulate ? <Siren size={14} className="text-muted" /> : <Wrench size={14} className="text-muted" />}
          {message && <span className="text-xs text-muted">{message}</span>}
        </div>
      </div>
    </section>
  )
}
