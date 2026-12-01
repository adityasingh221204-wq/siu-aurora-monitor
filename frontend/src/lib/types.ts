export type PortalStateName =
  | 'NOT_CONFIGURED'
  | 'MONITORING_ACTIVE'
  | 'CHECKING'
  | 'NOT_DECLARED'
  | 'RESULT_DETECTED'
  | 'SEAT_NUMBER_REQUIRED'
  | 'FEEDBACK_PENDING'
  | 'OTP_REQUIRED'
  | 'OTP_SUBMITTED'
  | 'RESULT_RETRIEVING'
  | 'RESULT_AVAILABLE'
  | 'PORTAL_UNAVAILABLE'
  | 'NETWORK_ERROR'
  | 'SESSION_EXPIRED'
  | 'INVALID_PRN'
  | 'INVALID_SEAT_NUMBER'
  | 'AUTHENTICATION_ERROR'
  | 'RATE_LIMITED'
  | 'CAPTCHA_REQUIRED'
  | 'UNKNOWN_PORTAL_STATE'
  | 'MONITORING_PAUSED'

export interface UserView {
  id: string
  email: string | null
  display_name: string | null
  created_at: string | null
  last_login_at: string | null
}

export interface AppReleaseInfo {
  android: {
    file_name: string
    size_bytes: number
    sha256: string
    published_at: string
    download_url: string
  } | null
  pwa: {
    available: boolean
    manifest: string
    display_mode: string
  }
  note: string | null
}

export interface AuthStatus {
  initialized: boolean
  authenticated: boolean
  setup_requires_token: boolean
  user: UserView | null
}

export interface PortalStateView {
  state: PortalStateName
  since: string | null
  season: string | null
  semester: number | null
  consecutive_failures: number
  last_error: string | null
  last_check_id?: string | null
}

export interface MonitoringConfigView {
  enabled: boolean
  interval_seconds: number
  paused_at?: string | null
  paused_reason: string | null
  notify_on_declaration: boolean
  notify_on_otp: boolean
  notify_on_outage: boolean
}

export interface StudentConfigView {
  prn_masked: string | null
  seat_number_masked: string | null
  email_masked: string | null
  configured: boolean
  semester: number
  institute: string | null
  programme: string | null
  batch: string | null
  season: string | null
  email_enabled: boolean
  updated_at: string | null
}

export interface CapabilitiesView {
  push_configured: boolean
  email_configured: boolean
  vapid_public_key: string | null
  min_interval_seconds: number
  max_interval_seconds: number
}

export interface ConfigResponse {
  student: StudentConfigView
  monitoring: MonitoringConfigView
  state: PortalStateView
  capabilities: CapabilitiesView
}

export interface CheckView {
  id: string
  started_at: string | null
  finished_at: string | null
  outcome: PortalStateName | null
  success: boolean
  http_status: number | null
  latency_ms: number | null
  season: string | null
  semester: number | null
  error_code: string | null
  error_message: string | null
  evidence: Record<string, unknown> | null
}

export interface MonitoringStatus {
  state: PortalStateView
  monitoring: MonitoringConfigView
  last_check: CheckView | null
  last_successful_check_at: string | null
  next_check_at: string | null
  in_flight: boolean
  in_flight_seconds: number | null
  checks_last_24h: number
  prn_configured: boolean
  seat_configured: boolean
}

export interface TransitionView {
  id: string
  previous_state: PortalStateName
  new_state: PortalStateName
  created_at: string | null
  evidence: Record<string, unknown> | null
  error_code: string | null
  error_message: string | null
  action_taken: string | null
  notification_sent: boolean
}

export interface NotificationView {
  id: string
  kind: string
  severity: 'info' | 'action' | 'warning' | 'error'
  title: string
  body: string
  url: string | null
  created_at: string | null
  read_at: string | null
  delivery_status: string
  delivery_attempts: number
}

export interface SubjectView {
  id: string
  code: string | null
  name: string
  marks: string | null
  max_marks: string | null
  grade: string | null
  grade_points: number | null
  credits: number | null
  status: string | null
  is_backlog: boolean
}

export interface DocumentView {
  id: string
  filename: string
  content_type: string
  size_bytes: number
  sha256: string
  created_at: string | null
  download_url: string
}

export interface ResultView {
  id: string
  semester: number | null
  season: string | null
  student_name: string | null
  prn_masked: string | null
  programme: string | null
  institute: string | null
  sgpa: number | null
  cgpa: number | null
  total_credits: number | null
  status: string | null
  declared_on: string | null
  source: string
  retrieved_at: string | null
  is_current: boolean
  sgpa_source: 'portal' | 'derived' | 'unavailable'
  documents: DocumentView[]
  subjects: SubjectView[]
  backlog_count: number
}

export interface HistoryItem {
  type: 'check' | 'transition' | 'audit'
  at: string | null
  id?: string
  [key: string]: unknown
}

export interface SystemStatus {
  healthy: boolean
  database: { ok: boolean; error: string | null; dialect: string }
  worker: {
    worker_id: string | null
    hostname: string | null
    version: string | null
    started_at: string | null
    last_heartbeat_at: string | null
    last_check_at: string | null
    next_check_at: string | null
    checks_completed: number
    checks_failed: number
    alive: boolean
    heartbeat_age_seconds: number | null
    scheduler: { running: boolean; worker_id: string; last_tick: string | null; jobs: string[] }
  }
  portal: { base_url: string; reachable: boolean | null; last_check: CheckView | null }
  monitoring: {
    enabled: boolean
    interval_seconds: number
    next_check_at: string | null
    in_flight: boolean
    in_flight_seconds: number | null
    pending_jobs: number
  }
  state: PortalStateView
  last_transition: TransitionView | null
  recent_errors: CheckView[]
  version: string
  environment: string
  server_time: string
}

export interface ObservationView {
  id: string
  stage: string
  fingerprint: string
  http_status: number | null
  byte_length: number | null
  excerpt: string | null
  created_at: string | null
}

export interface CheckResponse {
  status: 'succeeded' | 'failed' | 'skipped'
  state: PortalStateName
  check_id: string | null
  result_id: string | null
  otp_required: boolean
  message: string | null
  skipped_reason: string | null
}
