import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Activity, ListChecks, ScrollText, Workflow } from 'lucide-react'
import { EmptyState, PageHeader, Panel, Spinner, StateBadge } from '@/components/ui'
import { api } from '@/lib/api'
import { formatDateTime, relativeTime } from '@/lib/format'
import type { CheckView, HistoryItem, PortalStateName, TransitionView } from '@/lib/types'

const FILTERS = [
  { key: 'all', label: 'Everything', icon: Activity },
  { key: 'checks', label: 'Portal checks', icon: ListChecks },
  { key: 'transitions', label: 'State changes', icon: Workflow },
  { key: 'audit', label: 'Audit log', icon: ScrollText },
] as const

type FilterKey = (typeof FILTERS)[number]['key']

export default function HistoryPage() {
  const [kind, setKind] = useState<FilterKey>('all')
  const history = useQuery({
    queryKey: ['history', kind],
    queryFn: () => api.system.history(kind),
    refetchInterval: 30_000,
  })

  const items = history.data?.items ?? []

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Chronology"
        title="Monitoring history"
        description="Every portal check, state transition and account action, recorded server-side with sanitised evidence."
      />

      <div className="no-scrollbar -mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
        {FILTERS.map((filter) => (
          <button
            key={filter.key}
            onClick={() => setKind(filter.key)}
            className={`inline-flex shrink-0 items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
              kind === filter.key
                ? 'border-violet-400/40 bg-violet-500/15 text-violet-200'
                : 'border-white/10 bg-white/[0.02] text-slate-400 hover:border-white/20'
            }`}
          >
            <filter.icon className="h-3.5 w-3.5" />
            {filter.label}
          </button>
        ))}
      </div>

      <Panel>
        {history.isLoading ? (
          <div className="flex items-center justify-center py-12 text-slate-500">
            <Spinner className="mr-2 h-4 w-4" /> Loading history…
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={Activity}
            title="Nothing recorded yet"
            description="Once monitoring runs, every check and transition appears here with its evidence."
          />
        ) : (
          <ol className="relative space-y-3 before:absolute before:bottom-2 before:left-[7px] before:top-2 before:w-px before:bg-white/[0.08]">
            {items.map((item, index) => (
              <li key={`${item.type}-${item.id ?? index}`} className="relative pl-6">
                <span className="absolute left-0 top-2 grid h-3.5 w-3.5 place-items-center rounded-full border border-white/[0.15] bg-ink-850">
                  <span className={`h-1.5 w-1.5 rounded-full ${dotFor(item)}`} />
                </span>
                <HistoryRow item={item} />
              </li>
            ))}
          </ol>
        )}
      </Panel>
    </div>
  )
}

function dotFor(item: HistoryItem): string {
  if (item.type === 'check') {
    const check = item as unknown as CheckView
    return check.success ? 'bg-mint-400' : 'bg-rose-400'
  }
  if (item.type === 'transition') return 'bg-violet-400'
  return 'bg-sky-400'
}

function HistoryRow({ item }: { item: HistoryItem }) {
  if (item.type === 'transition') {
    const transition = item as unknown as TransitionView & { at: string | null }
    return (
      <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
        <div className="flex flex-wrap items-center gap-2">
          <StateBadge state={transition.previous_state as PortalStateName} size="sm" />
          <span className="text-[11px] text-slate-600">→</span>
          <StateBadge state={transition.new_state as PortalStateName} size="sm" />
          <span className="ml-auto text-[11px] text-slate-500">{relativeTime(transition.at)}</span>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
          {transition.action_taken && <span>action: {transition.action_taken}</span>}
          {transition.error_code && <span className="text-rose-400">error: {transition.error_code}</span>}
          <span>{transition.notification_sent ? 'notification sent' : 'no notification'}</span>
          <span>{formatDateTime(transition.at)}</span>
        </div>
        {transition.error_message && (
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">{transition.error_message}</p>
        )}
      </div>
    )
  }

  if (item.type === 'check') {
    const check = item as unknown as CheckView & { at: string | null }
    return (
      <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`chip ${check.success ? 'border-mint-500/30 bg-mint-500/10 text-mint-300' : 'border-rose-500/30 bg-rose-500/10 text-rose-300'}`}>
            {check.success ? 'success' : 'failure'}
          </span>
          {check.outcome && <StateBadge state={check.outcome} size="sm" />}
          <span className="ml-auto text-[11px] text-slate-500">{relativeTime(check.at)}</span>
        </div>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-500">
          <span>HTTP {check.http_status ?? '—'}</span>
          <span>{check.latency_ms ?? '—'} ms</span>
          <span>{check.season ?? 'season unknown'}</span>
          {check.error_code && <span className="text-rose-400">{check.error_code}</span>}
          <span>{formatDateTime(check.at)}</span>
        </div>
        {check.error_message && <p className="mt-1.5 text-[11px] text-slate-500">{check.error_message}</p>}
      </div>
    )
  }

  const audit = item as unknown as { event: string; actor: string; at: string | null; detail?: Record<string, unknown> | null }
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-white/[0.05] bg-white/[0.015] px-3 py-2.5">
      <span className="chip border-sky-500/25 bg-sky-500/10 text-sky-300">{audit.event}</span>
      <span className="text-[11px] text-slate-500">by {audit.actor}</span>
      <span className="ml-auto text-[11px] text-slate-500">{relativeTime(audit.at)}</span>
    </div>
  )
}
