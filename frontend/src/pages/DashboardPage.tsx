import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  ArrowUpRight,
  CalendarClock,
  Clock3,
  GraduationCap,
  KeyRound,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  ServerCog,
  Settings2,
  Sparkles,
} from 'lucide-react'
import Hero3D from '@/components/Hero3D'
import OtpDialog from '@/components/OtpDialog'
import { Alert, PageHeader, Panel, SectionHeader, Spinner, StateBadge, StatTile } from '@/components/ui'
import { api, ApiError } from '@/lib/api'
import { countdown, formatDateTime, formatInterval, relativeTime } from '@/lib/format'
import { stateMeta, toneClasses } from '@/lib/stateMeta'
import { useNow } from '@/hooks/usePrefersReducedMotion'
import type { PortalStateName } from '@/lib/types'

export default function DashboardPage() {
  const queryClient = useQueryClient()
  const now = useNow(1000)
  const [otpOpen, setOtpOpen] = useState(false)
  const [feedback, setFeedback] = useState<{ tone: 'good' | 'bad' | 'warn'; text: string } | null>(null)

  const status = useQuery({ queryKey: ['monitoring'], queryFn: api.monitoring.status, refetchInterval: 15_000 })
  const config = useQuery({ queryKey: ['config'], queryFn: api.config.get })
  const transitions = useQuery({
    queryKey: ['history', 'transitions'],
    queryFn: () => api.system.history('transitions'),
    refetchInterval: 60_000,
  })
  const notifications = useQuery({ queryKey: ['notifications'], queryFn: api.notifications.list })

  const check = useMutation({
    mutationFn: api.monitoring.check,
    onSuccess: (result) => {
      const meta = stateMeta(result.state as PortalStateName)
      setFeedback({
        tone: result.status === 'failed' ? 'warn' : 'good',
        text: `Check complete — ${meta.label.toLowerCase()}.${result.message ? ` ${result.message}` : ''}`,
      })
      if (result.otp_required) setOtpOpen(true)
      void queryClient.invalidateQueries()
    },
    onError: (error) => {
      setFeedback({ tone: 'bad', text: error instanceof ApiError ? error.message : 'Check failed' })
    },
  })

  const toggleMonitoring = useMutation({
    mutationFn: (enabled: boolean) => api.config.updateMonitoring({ enabled }),
    onSuccess: () => queryClient.invalidateQueries(),
  })

  const data = status.data
  const meta = stateMeta(data?.state.state)
  const tone = toneClasses[meta.tone]
  const state = data?.state.state ?? 'NOT_CONFIGURED'
  const unread = notifications.data?.unread ?? 0
  const recent = (transitions.data?.items ?? []).slice(0, 6)
  const needsOtp = state === 'OTP_REQUIRED'
  const configured = Boolean(data?.prn_configured)
  const paused = data?.monitoring.enabled === false

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Overview"
        title="Result monitor"
        description="A dependable cloud worker watches the official SIU result portal and tells you only when something meaningful changes."
        actions={
          <>
            <button
              onClick={() => toggleMonitoring.mutate(paused)}
              disabled={!configured || toggleMonitoring.isPending}
              className="btn-ghost"
            >
              {paused ? <PlayCircle className="h-4 w-4" /> : <PauseCircle className="h-4 w-4" />}
              {paused ? 'Resume' : 'Pause'}
            </button>
            <button
              onClick={() => check.mutate()}
              disabled={!configured || check.isPending || data?.in_flight}
              className="btn-primary"
            >
              {check.isPending ? <Spinner /> : <RefreshCw className="h-4 w-4" />}
              Check now
            </button>
          </>
        }
      />

      {!configured && (
        <Alert tone="warn" title="Add your PRN to start monitoring">
          Monitoring cannot begin until a PRN is stored. Open{' '}
          <Link to="/settings" className="underline">
            Settings
          </Link>{' '}
          to add your PRN and seat number.
        </Alert>
      )}

      {feedback && (
        <Alert tone={feedback.tone === 'good' ? 'good' : feedback.tone === 'warn' ? 'warn' : 'bad'} title="Latest check">
          {feedback.text}
        </Alert>
      )}

      {needsOtp && (
        <Alert tone="info" title="Portal verification required">
          The portal is holding your result behind OTP verification. Enter the OTP to release it.
          <div className="mt-3">
            <button onClick={() => setOtpOpen(true)} className="btn-primary">
              <KeyRound className="h-4 w-4" /> Enter OTP
            </button>
          </div>
        </Alert>
      )}

      {/* Hero state panel */}
      <Panel className="overflow-hidden">
        <div className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr] lg:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <StateBadge state={state} />
              <span className="chip border-white/10 bg-white/[0.04] text-slate-400">
                {data?.state.season ?? config.data?.student.season ?? 'season pending'}
              </span>
              {data?.in_flight && (
                <span className="chip border-sky-500/30 bg-sky-500/10 text-sky-300">
                  <Spinner className="h-3 w-3" /> check running
                </span>
              )}
              {paused && <span className="chip border-white/10 bg-white/[0.04] text-slate-400">paused</span>}
            </div>

            <h2 className="mt-4 text-2xl font-semibold sm:text-[28px]">{meta.headline}</h2>
            <p className="mt-2 max-w-lg text-sm leading-relaxed text-slate-400">{meta.detail}</p>

            <div className={`mt-5 rounded-2xl border p-3.5 ${tone.border} ${tone.bg}`}>
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs">
                <span className="text-slate-400">
                  Last check <span className="font-medium text-white">{relativeTime(data?.last_check?.started_at)}</span>
                </span>
                <span className="text-slate-400">
                  Next check{' '}
                  <span className="font-medium text-white">
                    {paused ? 'paused' : countdown(data?.next_check_at ?? undefined, now)}
                  </span>
                </span>
                <span className="text-slate-400">
                  Semester <span className="font-medium text-white">{config.data?.student.semester ?? '—'}</span>
                </span>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap gap-2">
              <Link to="/result" className="btn-ghost">
                <GraduationCap className="h-4 w-4" /> View result
              </Link>
              <Link to="/history" className="btn-ghost">
                <Activity className="h-4 w-4" /> Activity
              </Link>
              <Link to="/settings" className="btn-ghost">
                <Settings2 className="h-4 w-4" /> Configure
              </Link>
            </div>
          </div>

          <div className="relative h-44 sm:h-56 lg:h-64">
            <Hero3D className="h-full w-full" />
          </div>
        </div>
      </Panel>

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatTile
          label="Last successful check"
          value={data?.last_successful_check_at ? relativeTime(data.last_successful_check_at) : '—'}
          hint={formatDateTime(data?.last_successful_check_at)}
          icon={Clock3}
          accent="mint"
        />
        <StatTile
          label="Next scheduled"
          value={paused ? 'Paused' : countdown(data?.next_check_at ?? undefined, now)}
          hint={data ? `Every ${formatInterval(data.monitoring.interval_seconds)}` : undefined}
          icon={CalendarClock}
          accent="violet"
        />
        <StatTile
          label="Checks (24 h)"
          value={data?.checks_last_24h ?? 0}
          hint="Bounded by portal tolerance"
          icon={Activity}
          accent="sky"
        />
        <StatTile
          label="Unread alerts"
          value={unread}
          hint={unread > 0 ? 'Open notifications' : 'Nothing pending'}
          icon={Sparkles}
          accent={unread > 0 ? 'amber' : 'mint'}
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Panel>
          <SectionHeader
            title="Recent activity"
            subtitle="State transitions recorded by the monitoring engine, newest first."
            action={
              <Link to="/history" className="btn-ghost !px-3 !py-1.5 text-xs">
                All activity <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            }
          />
          <div className="space-y-2">
            {recent.length === 0 && (
              <p className="rounded-xl border border-dashed border-white/10 px-4 py-8 text-center text-sm text-slate-500">
                No transitions recorded yet. The first check will create one.
              </p>
            )}
            {recent.map((item) => {
              const row = item as unknown as {
                id: string
                previous_state: PortalStateName
                new_state: PortalStateName
                at: string | null
                action_taken: string | null
                notification_sent: boolean
              }
              return (
                <div key={row.id} className="flex items-center gap-3 rounded-xl border border-white/[0.05] bg-white/[0.02] px-3 py-2.5">
                  <StateBadge state={row.new_state} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs text-slate-400">
                      {row.previous_state.replace(/_/g, ' ').toLowerCase()} →{' '}
                      <span className="text-slate-200">{row.new_state.replace(/_/g, ' ').toLowerCase()}</span>
                    </p>
                    <p className="truncate text-[11px] text-slate-600">{row.action_taken ?? 'recorded'}</p>
                  </div>
                  <span className="shrink-0 text-[11px] text-slate-500">{relativeTime(row.at)}</span>
                </div>
              )
            })}
          </div>
        </Panel>

        <div className="space-y-5">
          <Panel>
            <SectionHeader title="Monitoring controls" />
            <div className="space-y-3">
              <ControlRow
                icon={ServerCog}
                label="Cloud worker"
                value={paused ? 'Paused' : 'Active'}
                tone={paused ? 'text-slate-300' : 'text-mint-400'}
                hint={`Every ${formatInterval(data?.monitoring.interval_seconds ?? 300)}`}
              />
              <ControlRow
                icon={RefreshCw}
                label="In-flight check"
                value={data?.in_flight ? 'Running' : 'Idle'}
                tone={data?.in_flight ? 'text-sky-400' : 'text-slate-300'}
                hint={data?.in_flight ? `${data.in_flight_seconds ?? 0}s elapsed` : 'single-flight lock free'}
              />
              <ControlRow
                icon={GraduationCap}
                label="Seat number"
                value={data?.seat_configured ? 'Stored' : 'Missing'}
                tone={data?.seat_configured ? 'text-mint-400' : 'text-amber-400'}
                hint={data?.seat_configured ? 'encrypted at rest' : 'needed for OTP workflows'}
              />
            </div>
          </Panel>

          <Panel>
            <SectionHeader title="Latest alert" subtitle="Notifications are event-driven, never per-check." />
            {(() => {
              const latest = notifications.data?.notifications?.[0]
              if (!latest) {
                return <p className="text-sm text-slate-500">No notifications yet. That is normal while the result is undeclared.</p>
              }
              return (
                <div>
                  <div className="flex items-center gap-2">
                    <StateBadge state={latest.severity === 'action' ? 'OTP_REQUIRED' : 'MONITORING_ACTIVE'} size="sm" />
                    <span className="text-[11px] text-slate-500">{relativeTime(latest.created_at)}</span>
                  </div>
                  <p className="mt-2 text-sm font-medium text-white">{latest.title}</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">{latest.body}</p>
                  <Link to="/notifications" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-violet-300 hover:text-violet-200">
                    Open notifications <ArrowUpRight className="h-3 w-3" />
                  </Link>
                </div>
              )
            })()}
          </Panel>
        </div>
      </div>

      <OtpDialog
        open={otpOpen}
        onClose={() => setOtpOpen(false)}
        onSuccess={() => {
          setFeedback({ tone: 'good', text: 'OTP accepted — retrieving your result now.' })
          void queryClient.invalidateQueries()
        }}
        canRequest={Boolean(data?.seat_configured)}
      />
    </div>
  )
}

function ControlRow({
  icon: Icon,
  label,
  value,
  hint,
  tone,
}: {
  icon: React.ComponentType<{ className?: string }>
  label: string
  value: string
  hint: string
  tone: string
}) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-white/[0.05] bg-white/[0.02] px-3 py-2.5">
      <div className="grid h-8 w-8 place-items-center rounded-lg bg-white/[0.04]">
        <Icon className="h-4 w-4 text-slate-400" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-xs text-slate-500">{label}</p>
        <p className={`text-sm font-semibold ${tone}`}>{value}</p>
      </div>
      <span className="text-[11px] text-slate-600">{hint}</span>
    </div>
  )
}
