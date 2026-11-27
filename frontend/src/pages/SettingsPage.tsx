import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BellRing,
  Clock3,
  DatabaseZap,
  Fingerprint,
  Lock,
  LogOut,
  Mail,
  Save,
  ShieldCheck,
  Trash2,
  UserRound,
} from 'lucide-react'
import { Alert, Divider, PageHeader, Panel, SectionHeader, Spinner, Toggle } from '@/components/ui'
import { api, ApiError } from '@/lib/api'
import { formatInterval } from '@/lib/format'
import { usePush } from '@/hooks/usePush'

type Note = { tone: 'good' | 'bad'; text: string } | null

export default function SettingsPage() {
  const queryClient = useQueryClient()
  const [note, setNote] = useState<Note>(null)
  const config = useQuery({ queryKey: ['config'], queryFn: api.config.get })
  const push = usePush()

  const [student, setStudent] = useState({ prn: '', seat_number: '', semester: 5, institute: '', programme: '', batch: '', email: '' })
  const [password, setPassword] = useState({ current: '', next: '', confirm: '' })
  const [confirmDelete, setConfirmDelete] = useState('')
  const [interval, setIntervalValue] = useState(300)

  useEffect(() => {
    if (!config.data) return
    setStudent((prev) => ({
      ...prev,
      semester: config.data.student.semester,
      institute: config.data.student.institute ?? '',
      programme: config.data.student.programme ?? '',
      batch: config.data.student.batch ?? '',
    }))
    setIntervalValue(config.data.monitoring.interval_seconds)
  }, [config.data])

  const saveStudent = useMutation({
    mutationFn: () => {
      const payload: Record<string, unknown> = {
        semester: student.semester,
        institute: student.institute || undefined,
        programme: student.programme || undefined,
        batch: student.batch || undefined,
      }
      if (student.prn.trim()) payload.prn = student.prn.trim()
      if (student.seat_number.trim()) payload.seat_number = student.seat_number.trim()
      if (student.email.trim()) payload.email = student.email.trim()
      return api.config.updateStudent(payload)
    },
    onSuccess: () => {
      setNote({ tone: 'good', text: 'Student configuration saved and encrypted.' })
      setStudent((prev) => ({ ...prev, prn: '', seat_number: '', email: '' }))
      void queryClient.invalidateQueries()
    },
    onError: (error) => setNote({ tone: 'bad', text: error instanceof ApiError ? error.message : 'Save failed' }),
  })

  const saveMonitoring = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.config.updateMonitoring(payload),
    onSuccess: () => {
      setNote({ tone: 'good', text: 'Monitoring settings updated.' })
      void queryClient.invalidateQueries()
    },
    onError: (error) => setNote({ tone: 'bad', text: error instanceof ApiError ? error.message : 'Update failed' }),
  })

  const changePassword = useMutation({
    mutationFn: () => api.config.changePassword(password.current, password.next),
    onSuccess: () => {
      setNote({ tone: 'good', text: 'Password changed. Other sessions were signed out.' })
      setPassword({ current: '', next: '', confirm: '' })
    },
    onError: (error) => setNote({ tone: 'bad', text: error instanceof ApiError ? error.message : 'Password change failed' }),
  })

  const revoke = useMutation({
    mutationFn: api.config.revokeSessions,
    onSuccess: () => setNote({ tone: 'good', text: 'All sessions revoked. Please sign in again.' }),
  })

  const deleteData = useMutation({
    mutationFn: () => api.config.deleteData(true),
    onSuccess: (result) => {
      setNote({ tone: 'good', text: `Stored data deleted (${result.deleted_results} result record(s) removed).` })
      void queryClient.invalidateQueries()
    },
    onError: (error) => setNote({ tone: 'bad', text: error instanceof ApiError ? error.message : 'Deletion failed' }),
  })

  const monitoring = config.data?.monitoring
  const studentData = config.data?.student

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Configuration"
        title="Settings"
        description="Your PRN and seat number are encrypted at rest and never returned to the browser in clear text."
      />

      {note && <Alert tone={note.tone} title={note.tone === 'good' ? 'Saved' : 'Problem'}>{note.text}</Alert>}

      <Panel>
        <SectionHeader
          title="Student details"
          subtitle="Leave a field blank to keep the stored value. Entering a new PRN replaces the encrypted value."
        />
        <div className="mb-4 flex flex-wrap gap-2">
          <span className="chip border-white/10 bg-white/[0.04] text-slate-300">
            <Fingerprint className="h-3 w-3" /> PRN {studentData?.prn_masked ?? 'not set'}
          </span>
          <span className="chip border-white/10 bg-white/[0.04] text-slate-300">
            <UserRound className="h-3 w-3" /> Seat {studentData?.seat_number_masked ?? 'not set'}
          </span>
          <span className="chip border-white/10 bg-white/[0.04] text-slate-300">
            <Mail className="h-3 w-3" /> {studentData?.email_masked ?? 'no email'}
          </span>
          <span className="chip border-white/10 bg-white/[0.04] text-slate-400">
            season {studentData?.season ?? 'detected on first check'}
          </span>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="prn" label="Replace PRN" value={student.prn} onChange={(v) => setStudent((p) => ({ ...p, prn: v }))} placeholder={studentData?.prn_masked ?? 'Not set'} inputMode="numeric" />
          <Field id="seat" label="Replace seat number" value={student.seat_number} onChange={(v) => setStudent((p) => ({ ...p, seat_number: v }))} placeholder={studentData?.seat_number_masked ?? 'Not set'} />
          <Field id="semester" label="Semester" value={String(student.semester)} onChange={(v) => setStudent((p) => ({ ...p, semester: Number(v.replace(/\D/g, '')) || 1 }))} inputMode="numeric" />
          <Field id="email" label="Email for alerts (optional)" value={student.email} onChange={(v) => setStudent((p) => ({ ...p, email: v }))} placeholder={studentData?.email_masked ?? 'you@example.com'} type="email" />
          <Field id="institute" label="Institute (for declaration matching)" value={student.institute} onChange={(v) => setStudent((p) => ({ ...p, institute: v }))} placeholder="e.g. SIT, Pune" />
          <Field id="programme" label="Programme" value={student.programme} onChange={(v) => setStudent((p) => ({ ...p, programme: v }))} placeholder="e.g. B.Tech Computer Science" />
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-2">
          <button onClick={() => saveStudent.mutate()} disabled={saveStudent.isPending} className="btn-primary">
            {saveStudent.isPending ? <Spinner /> : <Save className="h-4 w-4" />}
            Save details
          </button>
        </div>
      </Panel>

      <Panel>
        <SectionHeader title="Monitoring" subtitle="The cloud worker checks the portal on this schedule, independent of your devices." />
        <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Clock3 className="h-4 w-4 text-violet-300" />
              <p className="text-sm font-medium text-white">Check interval</p>
            </div>
            <span className="font-display text-lg font-semibold text-white">{formatInterval(interval)}</span>
          </div>
          <input
            type="range"
            min={config.data?.capabilities.min_interval_seconds ?? 120}
            max={config.data?.capabilities.max_interval_seconds ?? 3600}
            step={60}
            value={interval}
            onChange={(event) => setIntervalValue(Number(event.target.value))}
            onMouseUp={() => saveMonitoring.mutate({ interval_seconds: interval })}
            onTouchEnd={() => saveMonitoring.mutate({ interval_seconds: interval })}
            className="mt-4 w-full accent-violet-500"
            aria-label="Monitoring interval"
          />
          <div className="mt-1 flex justify-between text-[10px] text-slate-600">
            <span>{formatInterval(config.data?.capabilities.min_interval_seconds ?? 120)}</span>
            <span>{formatInterval(config.data?.capabilities.max_interval_seconds ?? 3600)}</span>
          </div>
        </div>

        <div className="mt-3 divide-y divide-white/[0.05]">
          <Toggle
            checked={monitoring?.enabled ?? false}
            onChange={(next) => saveMonitoring.mutate({ enabled: next })}
            label="Monitoring enabled"
            description="Pausing stops all scheduled portal requests immediately."
          />
          <Toggle
            checked={monitoring?.notify_on_declaration ?? true}
            onChange={(next) => saveMonitoring.mutate({ notify_on_declaration: next })}
            label="Alert when the result is declared"
          />
          <Toggle
            checked={monitoring?.notify_on_otp ?? true}
            onChange={(next) => saveMonitoring.mutate({ notify_on_otp: next })}
            label="Alert when OTP verification is needed"
          />
          <Toggle
            checked={monitoring?.notify_on_outage ?? true}
            onChange={(next) => saveMonitoring.mutate({ notify_on_outage: next })}
            label="Alert on prolonged portal outages"
          />
        </div>
      </Panel>

      <Panel>
        <SectionHeader title="Notifications" subtitle="Device push is the primary channel; email is an optional fallback." />
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={push.subscribe}
            disabled={push.busy || push.state === 'subscribed' || push.state === 'unsupported' || push.state === 'unconfigured'}
            className="btn-primary"
          >
            {push.busy ? <Spinner /> : <BellRing className="h-4 w-4" />}
            {push.state === 'subscribed' ? 'This device is subscribed' : 'Enable device alerts'}
          </button>
        </div>
        <p className="mt-3 text-xs leading-relaxed text-slate-500">
          Push state: <span className="text-slate-300">{push.state}</span>.{' '}
          {config.data?.capabilities.email_configured
            ? 'Email delivery is configured on the server; enable it per-account by adding an email above.'
            : 'Email delivery is not configured on the server.'}
        </p>
      </Panel>

      <Panel>
        <SectionHeader title="Security" subtitle="Password changes sign out every other session immediately." />
        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="cur" label="Current password" value={password.current} onChange={(v) => setPassword((p) => ({ ...p, current: v }))} type="password" />
          <Field id="new" label="New password" value={password.next} onChange={(v) => setPassword((p) => ({ ...p, next: v }))} type="password" />
          <Field id="conf" label="Confirm new password" value={password.confirm} onChange={(v) => setPassword((p) => ({ ...p, confirm: v }))} type="password" />
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            onClick={() => {
              if (password.next !== password.confirm) {
                setNote({ tone: 'bad', text: 'New passwords do not match.' })
                return
              }
              changePassword.mutate()
            }}
            disabled={changePassword.isPending || !password.current || !password.next}
            className="btn-primary"
          >
            {changePassword.isPending ? <Spinner /> : <Lock className="h-4 w-4" />}
            Change password
          </button>
          <button onClick={() => revoke.mutate()} disabled={revoke.isPending} className="btn-ghost">
            <LogOut className="h-4 w-4" /> Revoke all sessions
          </button>
        </div>
      </Panel>

      <Panel className="border-rose-500/20">
        <SectionHeader
          title="Delete stored data"
          subtitle="Removes the encrypted PRN, seat number, email, device subscriptions, notifications, results and stored documents. This cannot be undone."
        />
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label htmlFor="confirm-delete" className="label mb-2 block">
              Type DELETE to confirm
            </label>
            <input
              id="confirm-delete"
              value={confirmDelete}
              onChange={(event) => setConfirmDelete(event.target.value)}
              className="field"
              placeholder="DELETE"
            />
          </div>
          <button
            onClick={() => deleteData.mutate()}
            disabled={confirmDelete.trim().toUpperCase() !== 'DELETE' || deleteData.isPending}
            className="btn-danger"
          >
            {deleteData.isPending ? <Spinner /> : <Trash2 className="h-4 w-4" />}
            Delete stored data
          </button>
        </div>
        <Divider />
        <div className="mt-3 grid gap-2 text-[11px] leading-relaxed text-slate-500 sm:grid-cols-2">
          <p className="flex items-start gap-2">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-mint-400" />
            Encryption key material lives only in server environment variables — never in the database or the browser.
          </p>
          <p className="flex items-start gap-2">
            <DatabaseZap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-400" />
            OTP values are never persisted. Only the metadata needed to resume a legitimate verification flow is stored.
          </p>
        </div>
      </Panel>
    </div>
  )
}

function Field({
  id,
  label,
  value,
  onChange,
  placeholder,
  type = 'text',
  inputMode,
}: {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  type?: string
  inputMode?: 'numeric' | 'text' | 'email'
}) {
  return (
    <div>
      <label htmlFor={id} className="label mb-2 block">
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        inputMode={inputMode}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="field"
      />
    </div>
  )
}
