import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, BellRing, CheckCheck, Smartphone, TriangleAlert } from 'lucide-react'
import { Alert, EmptyState, PageHeader, Panel, SectionHeader, Spinner, StateBadge } from '@/components/ui'
import { api } from '@/lib/api'
import { formatDateTime, relativeTime } from '@/lib/format'
import { usePush } from '@/hooks/usePush'

export default function NotificationsPage() {
  const queryClient = useQueryClient()
  const notifications = useQuery({ queryKey: ['notifications'], queryFn: api.notifications.list })
  const push = usePush()

  const markRead = useMutation({
    mutationFn: (id?: string) => api.notifications.markRead(id),
    onSuccess: () => queryClient.invalidateQueries(),
  })
  const testPush = useMutation({
    mutationFn: api.notifications.test,
    onSuccess: () => queryClient.invalidateQueries(),
  })

  const items = notifications.data?.notifications ?? []
  const unread = notifications.data?.unread ?? 0

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Alerts"
        title="Notifications"
        description="Event-driven alerts for declarations, OTP requirements and portal problems. Deduplicated server-side so nothing repeats."
        actions={
          <button onClick={() => markRead.mutate(undefined)} disabled={unread === 0} className="btn-ghost">
            <CheckCheck className="h-4 w-4" /> Mark all read
          </button>
        }
      />

      <Panel>
        <SectionHeader
          title="Push notifications"
          subtitle="Web Push works on Android and desktop without a third-party account. On iPhone, add the app to your Home Screen first."
        />
        {push.state === 'unsupported' && (
          <Alert tone="warn" title="This browser does not support push">
            You can still use the monitor; alerts remain available inside the app.
          </Alert>
        )}
        {push.state === 'unconfigured' && (
          <Alert tone="warn" title="Push is not configured on the server">
            Add VAPID keys on the backend (see the deployment guide) to enable device push.
          </Alert>
        )}
        {push.state === 'denied' && (
          <Alert tone="bad" title="Notifications are blocked">
            Allow notifications for this site in your browser settings, then reload.
          </Alert>
        )}
        {push.error && <Alert tone="bad" title="Push error">{push.error}</Alert>}

        <div className="mt-4 flex flex-wrap items-center gap-2">
          {push.state !== 'subscribed' ? (
            <button
              onClick={push.subscribe}
              disabled={push.busy || push.state === 'unsupported' || push.state === 'unconfigured'}
              className="btn-primary"
            >
              {push.busy ? <Spinner /> : <BellRing className="h-4 w-4" />}
              Enable device alerts
            </button>
          ) : (
            <>
              <span className="chip border-mint-500/30 bg-mint-500/10 text-mint-300">
                <Smartphone className="h-3 w-3" /> this device is subscribed
              </span>
              <button onClick={push.unsubscribe} disabled={push.busy} className="btn-ghost">
                Disable on this device
              </button>
              <button
                onClick={() => testPush.mutate()}
                disabled={testPush.isPending}
                className="btn-ghost"
              >
                {testPush.isPending ? <Spinner /> : <Bell className="h-4 w-4" />}
                Send test
              </button>
            </>
          )}
        </div>
        {testPush.data && (
          <p className="mt-2 text-xs text-slate-500">
            Test sent to {testPush.data.sent} of {testPush.data.devices} device(s).
          </p>
        )}
        {testPush.error && (
          <p className="mt-2 flex items-center gap-1.5 text-xs text-rose-400">
            <TriangleAlert className="h-3.5 w-3.5" /> {String(testPush.error)}
          </p>
        )}
      </Panel>

      <Panel>
        <SectionHeader title="History" subtitle={unread > 0 ? `${unread} unread` : 'All caught up'} />
        {notifications.isLoading ? (
          <div className="flex justify-center py-10 text-slate-500">
            <Spinner />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={Bell}
            title="No notifications yet"
            description="Silence is expected while the result is undeclared. You will only hear about meaningful changes."
          />
        ) : (
          <div className="space-y-2">
            {items.map((notification) => {
              const isUnread = !notification.read_at
              return (
                <button
                  key={notification.id}
                  onClick={() => isUnread && markRead.mutate(notification.id)}
                  className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition ${
                    isUnread
                      ? 'border-violet-400/25 bg-violet-500/[0.07] hover:bg-violet-500/10'
                      : 'border-white/[0.05] bg-white/[0.015] hover:bg-white/[0.03]'
                  }`}
                >
                  <span
                    className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                      notification.severity === 'error'
                        ? 'bg-rose-400'
                        : notification.severity === 'warning'
                          ? 'bg-amber-400'
                          : notification.severity === 'action'
                            ? 'bg-violet-400'
                            : 'bg-mint-400'
                    }`}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className={`text-sm ${isUnread ? 'font-semibold text-white' : 'font-medium text-slate-200'}`}>
                        {notification.title}
                      </p>
                      <StateBadge state={severityToState(notification.severity)} size="sm" />
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-400">{notification.body}</p>
                    <p className="mt-1.5 text-[11px] text-slate-600">
                      {relativeTime(notification.created_at)} · {formatDateTime(notification.created_at)} · delivery:{' '}
                      {notification.delivery_status}
                    </p>
                  </div>
                </button>
              )
            })}
          </div>
        )}
      </Panel>
    </div>
  )
}

function severityToState(severity: string) {
  switch (severity) {
    case 'error':
      return 'INVALID_PRN' as const
    case 'warning':
      return 'PORTAL_UNAVAILABLE' as const
    case 'action':
      return 'OTP_REQUIRED' as const
    default:
      return 'MONITORING_ACTIVE' as const
  }
}
