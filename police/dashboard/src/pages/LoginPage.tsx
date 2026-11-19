import { ShieldCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'

import { errorText } from '../api'
import { useAuth } from '../auth'

export function LoginPage() {
  const { user, login } = useAuth()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/live" replace />

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError(null)
    try {
      await login(String(form.get('username')), String(form.get('password')))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const input = 'mt-1 w-full rounded-md border border-border bg-surface-2 px-3 py-2 text-sm outline-none focus:border-primary'
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <form onSubmit={onSubmit} className="w-full max-w-sm space-y-4 rounded-xl border border-border bg-surface p-6">
        <div className="flex items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-white">
            <ShieldCheck size={20} />
          </span>
          <div>
            <h1 className="font-bold">Police Control Room</h1>
            <p className="text-xs text-muted">MyCityAI · authorised staff only · every action is logged</p>
          </div>
        </div>
        <label className="block text-xs text-muted">
          Username
          <input name="username" required autoComplete="username" className={input} />
        </label>
        <label className="block text-xs text-muted">
          Password
          <input name="password" type="password" required autoComplete="current-password" className={input} />
        </label>
        {error && <p role="alert" className="rounded-md bg-alert-red/15 px-3 py-2 text-sm text-red-300">{error}</p>}
        <button type="submit" disabled={busy} className="w-full rounded-md bg-primary py-2 text-sm font-semibold text-white disabled:opacity-60">
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </div>
  )
}
