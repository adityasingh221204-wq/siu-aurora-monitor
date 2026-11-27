import type { PortalStateName } from './types'

export type Tone = 'neutral' | 'active' | 'good' | 'warn' | 'bad' | 'action'

export interface StateMeta {
  label: string
  tone: Tone
  headline: string
  detail: string
  needsAction: boolean
}

export const STATE_META: Record<PortalStateName, StateMeta> = {
  NOT_CONFIGURED: {
    label: 'Not configured',
    tone: 'neutral',
    headline: 'Add your PRN to begin',
    detail: 'Monitoring starts once your PRN is saved. Your details are encrypted at rest.',
    needsAction: true,
  },
  MONITORING_ACTIVE: {
    label: 'Monitoring active',
    tone: 'good',
    headline: 'Monitoring the portal',
    detail: 'The cloud worker is checking the official SIU result portal on schedule.',
    needsAction: false,
  },
  CHECKING: {
    label: 'Checking',
    tone: 'active',
    headline: 'Contacting the portal',
    detail: 'A check is in progress. The portal can take a few seconds to respond.',
    needsAction: false,
  },
  NOT_DECLARED: {
    label: 'Not declared',
    tone: 'neutral',
    headline: 'Result not declared yet',
    detail: 'The portal reports no result for this PRN and season. Monitoring continues silently.',
    needsAction: false,
  },
  RESULT_DETECTED: {
    label: 'Result detected',
    tone: 'action',
    headline: 'Your result is available',
    detail: 'The portal has released the result. Continuing to retrieve it.',
    needsAction: true,
  },
  SEAT_NUMBER_REQUIRED: {
    label: 'Seat number required',
    tone: 'action',
    headline: 'Seat number needed',
    detail: 'The portal is asking for your seat number before it will show the result.',
    needsAction: true,
  },
  FEEDBACK_PENDING: {
    label: 'Feedback pending',
    tone: 'action',
    headline: 'University feedback required',
    detail: 'The result is declared, but the university requires feedback before it can be viewed.',
    needsAction: true,
  },
  OTP_REQUIRED: {
    label: 'OTP required',
    tone: 'action',
    headline: 'Verification needed',
    detail: 'Enter the OTP the university sent you to release the result.',
    needsAction: true,
  },
  OTP_SUBMITTED: {
    label: 'OTP submitted',
    tone: 'active',
    headline: 'Verifying OTP',
    detail: 'The portal is verifying the OTP you entered.',
    needsAction: false,
  },
  RESULT_RETRIEVING: {
    label: 'Retrieving',
    tone: 'active',
    headline: 'Retrieving your result',
    detail: 'Downloading and validating the official result document.',
    needsAction: false,
  },
  RESULT_AVAILABLE: {
    label: 'Result available',
    tone: 'good',
    headline: 'Result retrieved',
    detail: 'The official result has been retrieved and stored securely.',
    needsAction: false,
  },
  PORTAL_UNAVAILABLE: {
    label: 'Portal unavailable',
    tone: 'warn',
    headline: 'Portal unreachable',
    detail: 'The SIU portal is not responding. Retrying with backoff — this is not a result state.',
    needsAction: false,
  },
  NETWORK_ERROR: {
    label: 'Network error',
    tone: 'warn',
    headline: 'Network problem',
    detail: 'The worker could not reach the portal. Retrying automatically.',
    needsAction: false,
  },
  SESSION_EXPIRED: {
    label: 'Session expired',
    tone: 'warn',
    headline: 'Portal session expired',
    detail: 'A fresh legitimate portal session will be established on the next check.',
    needsAction: false,
  },
  INVALID_PRN: {
    label: 'PRN rejected',
    tone: 'bad',
    headline: 'Portal rejected the PRN',
    detail: 'Check the PRN in Settings — the portal did not accept it.',
    needsAction: true,
  },
  INVALID_SEAT_NUMBER: {
    label: 'Seat rejected',
    tone: 'bad',
    headline: 'Seat number rejected',
    detail: 'Update your seat number in Settings and recheck.',
    needsAction: true,
  },
  AUTHENTICATION_ERROR: {
    label: 'Verification failed',
    tone: 'bad',
    headline: 'Verification failed',
    detail: 'The portal refused the verification step. Manual intervention is required.',
    needsAction: true,
  },
  RATE_LIMITED: {
    label: 'Rate limited',
    tone: 'warn',
    headline: 'Slowing down for the portal',
    detail: 'The portal asked the monitor to reduce request frequency. Backoff applied.',
    needsAction: false,
  },
  CAPTCHA_REQUIRED: {
    label: 'Manual check needed',
    tone: 'action',
    headline: 'CAPTCHA presented',
    detail: 'Automation stopped. CAPTCHAs are never bypassed — complete the step on the portal.',
    needsAction: true,
  },
  UNKNOWN_PORTAL_STATE: {
    label: 'Unrecognised response',
    tone: 'warn',
    headline: 'Portal response changed',
    detail: 'The portal returned something the monitor does not recognise. Diagnostics were recorded.',
    needsAction: true,
  },
  MONITORING_PAUSED: {
    label: 'Paused',
    tone: 'neutral',
    headline: 'Monitoring paused',
    detail: 'No scheduled portal requests are made while paused.',
    needsAction: false,
  },
}

export const toneClasses: Record<Tone, { text: string; border: string; bg: string; dot: string }> = {
  neutral: { text: 'text-slate-300', border: 'border-white/10', bg: 'bg-white/5', dot: 'bg-slate-400' },
  active: { text: 'text-sky-400', border: 'border-sky-500/30', bg: 'bg-sky-500/10', dot: 'bg-sky-400' },
  good: { text: 'text-mint-400', border: 'border-mint-500/30', bg: 'bg-mint-500/10', dot: 'bg-mint-400' },
  warn: { text: 'text-amber-400', border: 'border-amber-500/30', bg: 'bg-amber-500/10', dot: 'bg-amber-400' },
  bad: { text: 'text-rose-400', border: 'border-rose-500/30', bg: 'bg-rose-500/10', dot: 'bg-rose-400' },
  action: { text: 'text-violet-300', border: 'border-violet-400/40', bg: 'bg-violet-500/15', dot: 'bg-violet-400' },
}

export function stateMeta(state: PortalStateName | undefined | null): StateMeta {
  if (!state) return STATE_META.UNKNOWN_PORTAL_STATE
  return STATE_META[state] ?? STATE_META.UNKNOWN_PORTAL_STATE
}
