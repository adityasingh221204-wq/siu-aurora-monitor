import { useState } from 'react'
import { KeyRound, Lock, UserRound } from 'lucide-react'
import { AuthLayout } from '@/pages/LoginPage'
import { Spinner } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { ApiError } from '@/lib/api'

export default function SetupPage() {
  const { setup } = useAuth()
  const [form, setForm] = useState({
    setup_token: '',
    password: '',
    confirm: '',
    prn: '',
    seat_number: '',
    display_name: '',
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const update = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (form.password !== form.confirm) {
      setError('Passwords do not match.')
      return
    }
    if (form.password.length < 12) {
      setError('Use at least 12 characters for the access password.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await setup({
        password: form.password,
        setup_token: form.setup_token,
        display_name: form.display_name || undefined,
        prn: form.prn || undefined,
        seat_number: form.seat_number || undefined,
      })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Setup failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout
      title="First-run setup"
      subtitle="Create the single owner account for this monitor. This happens once; after that the app is locked to your password."
    >
      <form onSubmit={submit} className="space-y-4">
        <Field
          id="setup_token"
          label="Setup token"
          icon={KeyRound}
          value={form.setup_token}
          onChange={update('setup_token')}
          placeholder="From the server SETUP_TOKEN"
          required
        />
        <Field
          id="display_name"
          label="Display name (optional)"
          icon={UserRound}
          value={form.display_name}
          onChange={update('display_name')}
          placeholder="Your name"
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            id="password"
            type="password"
            label="Access password"
            icon={Lock}
            value={form.password}
            onChange={update('password')}
            placeholder="12+ characters"
            autoComplete="new-password"
            required
          />
          <Field
            id="confirm"
            type="password"
            label="Confirm password"
            icon={Lock}
            value={form.confirm}
            onChange={update('confirm')}
            autoComplete="new-password"
            required
          />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            id="prn"
            label="PRN (optional)"
            value={form.prn}
            onChange={update('prn')}
            placeholder="Your PRN"
            inputMode="numeric"
          />
          <Field
            id="seat_number"
            label="Seat number (optional)"
            value={form.seat_number}
            onChange={update('seat_number')}
            placeholder="Seat number"
          />
        </div>

        <p className="text-[11px] leading-relaxed text-slate-500">
          Credentials are encrypted at rest. You can add or change the PRN and seat number at any time in Settings.
        </p>

        {error && (
          <p role="alert" className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
            {error}
          </p>
        )}

        <button type="submit" disabled={busy} className="btn-primary w-full py-3">
          {busy ? <Spinner /> : <Lock className="h-4 w-4" />}
          Create private account
        </button>
      </form>
    </AuthLayout>
  )
}

function Field({
  id,
  label,
  icon: Icon,
  ...props
}: {
  id: string
  label: string
  icon?: React.ComponentType<{ className?: string }>
} & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div>
      <label htmlFor={id} className="label mb-2 block">
        {label}
      </label>
      <div className="relative">
        {Icon && <Icon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />}
        <input id={id} className={`field ${Icon ? 'pl-10' : ''}`} {...props} />
      </div>
    </div>
  )
}
