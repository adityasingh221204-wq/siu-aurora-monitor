import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { KeyRound, Send, ShieldAlert, X } from 'lucide-react'
import { api, ApiError } from '@/lib/api'
import { Spinner } from '@/components/ui'

interface Props {
  open: boolean
  onClose: () => void
  onSuccess: () => void
  canRequest: boolean
}

export default function OtpDialog({ open, onClose, onSuccess, canRequest }: Props) {
  const [otp, setOtp] = useState('')
  const [busy, setBusy] = useState(false)
  const [requesting, setRequesting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  useEffect(() => {
    if (!open) {
      setOtp('')
      setError(null)
      setMessage(null)
    }
  }, [open])

  if (!open) return null

  const requestOtp = async () => {
    setRequesting(true)
    setError(null)
    try {
      const result = await api.monitoring.requestOtp()
      setMessage(result.message ?? 'OTP requested. Check the message sent by the university.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not request an OTP')
    } finally {
      setRequesting(false)
    }
  }

  const submit = async () => {
    if (otp.trim().length < 4) {
      setError('Enter the full OTP.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const result = await api.monitoring.submitOtp(otp.trim())
      if (result.status === 'succeeded') {
        onSuccess()
        onClose()
      } else {
        setError(result.message ?? 'The portal did not accept this OTP. Try again or request a new one.')
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'OTP verification failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[60] grid place-items-end sm:place-items-center">
      <div className="absolute inset-0 bg-black/75 backdrop-blur-sm" onClick={onClose} />
      <motion.div
        initial={{ y: 40, opacity: 0, scale: 0.98 }}
        animate={{ y: 0, opacity: 1, scale: 1 }}
        transition={{ type: 'spring', stiffness: 340, damping: 30 }}
        role="dialog"
        aria-modal="true"
        aria-label="Enter OTP"
        className="relative w-full max-w-md rounded-t-3xl border border-white/10 bg-ink-850 p-6 shadow-lift sm:rounded-3xl"
      >
        <div className="mb-5 flex items-start justify-between">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-violet-500/15">
              <KeyRound className="h-5 w-5 text-violet-300" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-white">Portal verification</h3>
              <p className="text-xs text-slate-400">The OTP is used once and never stored.</p>
            </div>
          </div>
          <button onClick={onClose} aria-label="Close" className="grid h-8 w-8 place-items-center rounded-lg border border-white/10">
            <X className="h-4 w-4 text-slate-400" />
          </button>
        </div>

        {!canRequest && (
          <div className="mb-4 flex gap-2 rounded-xl border border-amber-500/25 bg-amber-500/[0.07] p-3 text-xs text-amber-200">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            Add your seat number in Settings before requesting an OTP.
          </div>
        )}

        <label htmlFor="otp-input" className="label mb-2 block">
          One-time password
        </label>
        <input
          id="otp-input"
          value={otp}
          onChange={(event) => setOtp(event.target.value.replace(/\D/g, '').slice(0, 12))}
          inputMode="numeric"
          autoComplete="one-time-code"
          placeholder="••••••"
          className="field text-center font-mono text-xl tracking-[0.45em]"
          onKeyDown={(event) => {
            if (event.key === 'Enter') void submit()
          }}
        />

        {error && (
          <p role="alert" className="mt-3 rounded-lg border border-rose-500/25 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {error}
          </p>
        )}
        {message && !error && (
          <p className="mt-3 rounded-lg border border-mint-500/25 bg-mint-500/10 px-3 py-2 text-xs text-mint-300">{message}</p>
        )}

        <div className="mt-5 flex flex-col gap-2 sm:flex-row">
          <button onClick={requestOtp} disabled={requesting || !canRequest} className="btn-ghost flex-1">
            {requesting ? <Spinner /> : <Send className="h-4 w-4" />}
            Send OTP
          </button>
          <button onClick={submit} disabled={busy} className="btn-primary flex-1">
            {busy ? <Spinner /> : <KeyRound className="h-4 w-4" />}
            Verify
          </button>
        </div>
        <p className="mt-4 text-[11px] leading-relaxed text-slate-500">
          Sending an OTP asks the university to dispatch a real message to your registered contact. Automation never
          attempts to bypass OTP, CAPTCHA or feedback requirements.
        </p>
      </motion.div>
    </div>
  )
}
