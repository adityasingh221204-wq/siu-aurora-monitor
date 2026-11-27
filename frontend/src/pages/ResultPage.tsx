import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Download,
  FileText,
  GraduationCap,
  KeyRound,
  MessageSquareWarning,
  RefreshCw,
  ShieldCheck,
  TriangleAlert,
} from 'lucide-react'
import OtpDialog from '@/components/OtpDialog'
import { Alert, EmptyState, PageHeader, Panel, SectionHeader, Spinner, StateBadge, StatTile } from '@/components/ui'
import { api, ApiError } from '@/lib/api'
import { formatBytes, formatDateTime, relativeTime } from '@/lib/format'
import { stateMeta } from '@/lib/stateMeta'
import type { ResultView } from '@/lib/types'

export default function ResultPage() {
  const queryClient = useQueryClient()
  const [otpOpen, setOtpOpen] = useState(false)
  const [note, setNote] = useState<string | null>(null)

  const status = useQuery({ queryKey: ['monitoring'], queryFn: api.monitoring.status })
  const current = useQuery({ queryKey: ['result', 'current'], queryFn: api.results.current })

  const recheck = useMutation({
    mutationFn: api.monitoring.check,
    onSuccess: (result) => {
      setNote(result.message ?? 'Recheck complete.')
      if (result.otp_required) setOtpOpen(true)
      void queryClient.invalidateQueries()
    },
    onError: (error) => setNote(error instanceof ApiError ? error.message : 'Recheck failed'),
  })

  const state = status.data?.state.state ?? 'NOT_CONFIGURED'
  const meta = stateMeta(state)
  const result = current.data?.result ?? null

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Official record"
        title="Result"
        description="Everything shown here comes from the official SIU portal. Values the portal does not provide are shown as unavailable, never estimated."
        actions={
          <>
            <button onClick={() => recheck.mutate()} disabled={recheck.isPending} className="btn-ghost">
              {recheck.isPending ? <Spinner /> : <RefreshCw className="h-4 w-4" />}
              Recheck portal
            </button>
            {state === 'OTP_REQUIRED' && (
              <button onClick={() => setOtpOpen(true)} className="btn-primary">
                <KeyRound className="h-4 w-4" /> Enter OTP
              </button>
            )}
          </>
        }
      />

      {note && <Alert tone="info" title="Portal response">{note}</Alert>}

      <Panel>
        <div className="flex flex-wrap items-center gap-3">
          <StateBadge state={state} />
          <span className="text-sm text-slate-400">{meta.headline}</span>
          <span className="ml-auto text-xs text-slate-500">
            Season: {status.data?.state.season ?? '—'}
          </span>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-500">{meta.detail}</p>

        {state === 'FEEDBACK_PENDING' && (
          <div className="mt-4 rounded-2xl border border-amber-500/25 bg-amber-500/[0.07] p-4">
            <div className="flex items-start gap-3">
              <MessageSquareWarning className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
              <div>
                <p className="text-sm font-semibold text-amber-200">Feedback must be completed on the portal</p>
                <p className="mt-1 text-xs leading-relaxed text-amber-200/80">
                  The university blocks result access until student feedback is submitted. Complete it on the official
                  portal, then press <span className="font-semibold">Recheck portal</span>. The monitor never attempts to
                  bypass this requirement.
                </p>
              </div>
            </div>
          </div>
        )}

        {state === 'UNKNOWN_PORTAL_STATE' && (
          <div className="mt-4 rounded-2xl border border-amber-500/25 bg-amber-500/[0.07] p-4 text-xs leading-relaxed text-amber-200/90">
            The portal returned a response the monitor does not recognise. No result has been claimed. Sanitised
            diagnostics are available on the{' '}
            <Link to="/system" className="underline">
              System Status
            </Link>{' '}
            page.
          </div>
        )}
      </Panel>

      {result ? (
        <ResultDetail result={result} />
      ) : (
        <Panel>
          <EmptyState
            icon={GraduationCap}
            title="No retrieved result yet"
            description={
              state === 'NOT_DECLARED'
                ? 'The portal reports the result is not declared. Monitoring continues silently — you will be notified the moment it changes.'
                : 'A result will appear here only after the official portal releases it and the monitor retrieves and validates it.'
            }
            action={
              <Link to="/history" className="btn-ghost">
                View monitoring history
              </Link>
            }
          />
        </Panel>
      )}

      <OtpDialog
        open={otpOpen}
        onClose={() => setOtpOpen(false)}
        onSuccess={() => {
          setNote('OTP accepted — retrieving your result.')
          void queryClient.invalidateQueries()
        }}
        canRequest={Boolean(status.data?.seat_configured)}
      />
    </div>
  )
}

function ResultDetail({ result }: { result: ResultView }) {
  const hasSubjects = result.subjects.length > 0
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatTile label="SGPA" value={result.sgpa ?? '—'} hint={result.sgpa_source === 'derived' ? 'derived from grades' : 'from portal'} accent="violet" />
        <StatTile label="CGPA" value={result.cgpa ?? '—'} hint={result.cgpa ? 'from portal' : 'not provided'} accent="sky" />
        <StatTile label="Credits" value={result.total_credits ?? '—'} hint="total earned" accent="mint" />
        <StatTile
          label="Backlogs"
          value={result.backlog_count}
          hint={result.backlog_count > 0 ? 'subject(s) flagged' : 'none flagged'}
          accent={result.backlog_count > 0 ? 'rose' : 'mint'}
        />
      </div>

      <Panel>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <p className="label mb-1">Statement of marks</p>
            <h2 className="text-xl font-semibold">
              Semester {result.semester ?? '—'} · {result.season ?? 'season unknown'}
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              {result.student_name ?? 'Name not provided'} · {result.prn_masked ?? 'PRN hidden'}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              {[result.programme, result.institute].filter(Boolean).join(' · ') || 'Programme details not provided'}
            </p>
          </div>
          <div className="text-left sm:text-right">
            <span className="chip border-mint-500/30 bg-mint-500/10 text-mint-300">
              <ShieldCheck className="h-3 w-3" /> Retrieved {relativeTime(result.retrieved_at)}
            </span>
            <p className="mt-2 text-[11px] text-slate-500">Official source · SIU portal</p>
            <p className="text-[11px] text-slate-500">{formatDateTime(result.retrieved_at)}</p>
          </div>
        </div>

        {hasSubjects ? (
          <div className="mt-6 overflow-x-auto">
            <table className="w-full min-w-[540px] border-collapse text-sm">
              <thead>
                <tr className="border-b border-white/10 text-left">
                  <th className="pb-2.5 pr-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Subject</th>
                  <th className="pb-2.5 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Code</th>
                  <th className="pb-2.5 px-3 text-center text-[11px] font-semibold uppercase tracking-wider text-slate-500">Credits</th>
                  <th className="pb-2.5 px-3 text-center text-[11px] font-semibold uppercase tracking-wider text-slate-500">Grade</th>
                  <th className="pb-2.5 pl-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">Status</th>
                </tr>
              </thead>
              <tbody>
                {result.subjects.map((subject) => (
                  <tr key={subject.id} className="border-b border-white/[0.04] last:border-0">
                    <td className="py-3 pr-3">
                      <p className="font-medium text-slate-100">{subject.name}</p>
                      {subject.is_backlog && (
                        <span className="mt-1 inline-flex items-center gap-1 text-[10px] font-semibold text-rose-400">
                          <TriangleAlert className="h-3 w-3" /> backlog
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-3 font-mono text-xs text-slate-400">{subject.code ?? '—'}</td>
                    <td className="px-3 py-3 text-center text-slate-300">{subject.credits ?? '—'}</td>
                    <td className="px-3 py-3 text-center">
                      <span className="inline-flex min-w-8 justify-center rounded-md border border-white/10 bg-white/[0.04] px-1.5 py-0.5 font-mono text-xs font-semibold text-slate-100">
                        {subject.grade ?? '—'}
                      </span>
                    </td>
                    <td className="py-3 pl-3 text-right text-xs text-slate-400">{subject.status ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="mt-6 rounded-xl border border-dashed border-white/10 px-4 py-6 text-center text-sm text-slate-500">
            The portal did not provide subject-level rows in a recognisable table.
          </p>
        )}

        <p className="mt-5 text-[11px] leading-relaxed text-slate-500">
          Overall status: <span className="text-slate-300">{result.status ?? 'not provided'}</span> · Declared:{' '}
          <span className="text-slate-300">{result.declared_on ?? 'not provided'}</span>
          {result.sgpa_source === 'derived' && ' · SGPA derived from official grade points and credits.'}
        </p>
      </Panel>

      <Panel>
        <SectionHeader
          title="Official documents"
          subtitle="The original file exactly as released by the university, stored encrypted-at-rest behind your login."
        />
        {result.documents.length === 0 ? (
          <p className="rounded-xl border border-dashed border-white/10 px-4 py-6 text-center text-sm text-slate-500">
            The portal did not expose a downloadable document for this result.
          </p>
        ) : (
          <div className="space-y-2">
            {result.documents.map((document) => (
              <div
                key={document.id}
                className="flex items-center gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-3"
              >
                <div className="grid h-9 w-9 place-items-center rounded-lg bg-violet-500/10">
                  <FileText className="h-4 w-4 text-violet-300" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-white">{document.filename}</p>
                  <p className="text-[11px] text-slate-500">
                    {document.content_type} · {formatBytes(document.size_bytes)} · sha256 {document.sha256.slice(0, 12)}…
                  </p>
                </div>
                <a
                  href={document.download_url}
                  className="btn-ghost !px-3 !py-1.5 text-xs"
                  download={document.filename}
                  rel="noopener"
                >
                  <Download className="h-3.5 w-3.5" /> Download
                </a>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}
