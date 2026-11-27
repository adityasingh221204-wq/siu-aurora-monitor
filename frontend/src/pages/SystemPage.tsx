import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  AlertOctagon,
  Database,
  Globe2,
  HeartPulse,
  ServerCog,
  ShieldCheck,
  Timer,
} from 'lucide-react'
import { Alert, PageHeader, Panel, SectionHeader, Spinner, StateBadge, StatTile } from '@/components/ui'
import { api } from '@/lib/api'
import { formatDateTime, relativeTime } from '@/lib/format'

export default function SystemPage() {
  const status = useQuery({ queryKey: ['system'], queryFn: api.system.status, refetchInterval: 15_000 })
  const observations = useQuery({ queryKey: ['observations'], queryFn: api.system.observations, refetchInterval: 60_000 })

  if (status.isLoading) {
    return (
      <div className="flex items-center justify-center py-20 text-slate-500">
        <Spinner className="mr-2" /> Reading service health…
      </div>
    )
  }

  if (status.error || !status.data) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Operations" title="System status" />
        <Alert tone="bad" title="Status unavailable">
          The backend did not answer the health request. The worker may be restarting.
        </Alert>
      </div>
    )
  }

  const data = status.data

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Operations"
        title="System status"
        description="Live health of the worker, database, scheduler and portal connectivity. These values come from the running services, never from design constants."
        actions={
          <span className={`chip ${data.healthy ? 'border-mint-500/30 bg-mint-500/10 text-mint-300' : 'border-amber-500/30 bg-amber-500/10 text-amber-300'}`}>
            <HeartPulse className="h-3 w-3" /> {data.healthy ? 'all systems healthy' : 'degraded'}
          </span>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatTile label="Worker" value={data.worker.alive ? 'Alive' : 'Silent'} hint={relativeTime(data.worker.last_heartbeat_at)} icon={ServerCog} accent={data.worker.alive ? 'mint' : 'rose'} />
        <StatTile label="Database" value={data.database.ok ? 'Connected' : 'Error'} hint={data.database.dialect} icon={Database} accent={data.database.ok ? 'mint' : 'rose'} />
        <StatTile label="Portal" value={data.portal.reachable === null ? 'Unknown' : data.portal.reachable ? 'Reachable' : 'Unreachable'} hint={data.portal.base_url.replace('https://', '')} icon={Globe2} accent={data.portal.reachable ? 'sky' : 'amber'} />
        <StatTile label="Scheduler" value={data.worker.scheduler.running ? 'Running' : 'Stopped'} hint={`every ${data.monitoring.interval_seconds}s`} icon={Timer} accent={data.worker.scheduler.running ? 'mint' : 'rose'} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel>
          <SectionHeader title="Monitoring engine" />
          <dl className="space-y-2.5 text-sm">
            <Row label="State" value={<StateBadge state={data.state.state} size="sm" />} />
            <Row label="Season" value={data.state.season ?? '—'} />
            <Row label="Next check" value={formatDateTime(data.monitoring.next_check_at)} />
            <Row label="In flight" value={data.monitoring.in_flight ? 'yes' : 'no'} />
            <Row label="Pending jobs" value={String(data.monitoring.pending_jobs)} />
            <Row label="Consecutive failures" value={String(data.state.consecutive_failures)} />
            <Row label="Environment" value={`${data.environment} · v${data.version}`} />
          </dl>
        </Panel>

        <Panel>
          <SectionHeader title="Worker heartbeat" subtitle="A green indicator requires a recent heartbeat from the actual worker process." />
          <dl className="space-y-2.5 text-sm">
            <Row label="Worker id" value={<span className="font-mono text-xs">{data.worker.worker_id ?? '—'}</span>} />
            <Row label="Host" value={data.worker.hostname ?? '—'} />
            <Row label="Last heartbeat" value={`${relativeTime(data.worker.last_heartbeat_at)} (${data.worker.heartbeat_age_seconds ?? '—'}s)`} />
            <Row label="Last check" value={formatDateTime(data.worker.last_check_at)} />
            <Row label="Checks completed" value={String(data.worker.checks_completed)} />
            <Row label="Checks failed" value={String(data.worker.checks_failed)} />
            <Row label="Scheduler tick" value={relativeTime(data.worker.scheduler.last_tick)} />
          </dl>
        </Panel>
      </div>

      {data.last_transition && (
        <Panel>
          <SectionHeader title="Last state transition" subtitle="Evidence captured by the detector at the moment of the change." />
          <div className="flex flex-wrap items-center gap-2">
            <StateBadge state={data.last_transition.previous_state} size="sm" />
            <span className="text-xs text-slate-600">→</span>
            <StateBadge state={data.last_transition.new_state} size="sm" />
            <span className="ml-auto text-xs text-slate-500">{relativeTime(data.last_transition.created_at)}</span>
          </div>
          <p className="mt-2 text-xs text-slate-400">
            action: {data.last_transition.action_taken ?? '—'} · notification:{' '}
            {data.last_transition.notification_sent ? 'sent' : 'none'}
          </p>
          {data.last_transition.evidence && (
            <pre className="mt-3 max-h-40 overflow-auto rounded-xl border border-white/[0.06] bg-ink-950/70 p-3 text-[11px] leading-relaxed text-slate-400">
              {JSON.stringify(data.last_transition.evidence, null, 2)}
            </pre>
          )}
        </Panel>
      )}

      <Panel>
        <SectionHeader title="Recent failures" subtitle="Failures are recorded separately — they are never reported as an undeclared result." />
        {data.recent_errors.length === 0 ? (
          <p className="flex items-center gap-2 text-sm text-slate-500">
            <ShieldCheck className="h-4 w-4 text-mint-400" /> No failed checks recorded.
          </p>
        ) : (
          <div className="space-y-2">
            {data.recent_errors.map((check) => (
              <div key={check.id} className="rounded-xl border border-rose-500/20 bg-rose-500/[0.05] p-3">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {check.outcome && <StateBadge state={check.outcome} size="sm" />}
                  <span className="text-rose-300">{check.error_code ?? 'failure'}</span>
                  <span className="ml-auto text-slate-500">{relativeTime(check.started_at)}</span>
                </div>
                {check.error_message && <p className="mt-1 text-[11px] text-slate-400">{check.error_message}</p>}
              </div>
            ))}
          </div>
        )}
      </Panel>

      <Panel>
        <SectionHeader
          title="Portal response fingerprints"
          subtitle="A hash of each portal response shape. A change here is how layout drift is detected without storing personal data."
        />
        {observations.data?.observations?.length ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-left text-xs">
              <thead>
                <tr className="border-b border-white/10 text-[10px] uppercase tracking-wider text-slate-500">
                  <th className="pb-2 pr-3">When</th>
                  <th className="pb-2 px-3">Stage</th>
                  <th className="pb-2 px-3">HTTP</th>
                  <th className="pb-2 px-3">Bytes</th>
                  <th className="pb-2 pl-3">Fingerprint</th>
                </tr>
              </thead>
              <tbody>
                {(observations.data.observations ?? []).map((obs) => (
                  <tr key={obs.id} className="border-b border-white/[0.04] text-slate-400 last:border-0">
                    <td className="py-2 pr-3">{relativeTime(obs.created_at)}</td>
                    <td className="px-3">{obs.stage}</td>
                    <td className="px-3">{obs.http_status ?? '—'}</td>
                    <td className="px-3">{obs.byte_length ?? '—'}</td>
                    <td className="pl-3 font-mono text-[11px] text-slate-500">{obs.fingerprint.slice(0, 16)}…</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-slate-500">No portal observations recorded yet.</p>
        )}
      </Panel>

      <Panel>
        <SectionHeader title="Diagnostics" />
        <div className="rounded-xl border border-white/[0.06] bg-ink-950/60 p-4 text-xs leading-relaxed text-slate-400">
          <p className="flex items-start gap-2">
            <Activity className="mt-0.5 h-3.5 w-3.5 shrink-0 text-violet-300" />
            Server time {formatDateTime(data.server_time)} · next scheduled check {formatDateTime(data.monitoring.next_check_at)}
          </p>
          {!data.database.ok && (
            <p className="mt-2 flex items-start gap-2 text-rose-300">
              <AlertOctagon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              Database error: {data.database.error}
            </p>
          )}
        </div>
      </Panel>
    </div>
  )
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-white/[0.04] pb-2 last:border-0 last:pb-0">
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-right text-xs font-medium text-slate-200">{value}</dd>
    </div>
  )
}
