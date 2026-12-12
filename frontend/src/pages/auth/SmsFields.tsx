import { useEffect, useState } from 'react'
import { Button, Input } from '@/components/ui'
import { requestSmsCode } from '@/api/auth'
import { useAuthRequest } from './useAuthRequest'
import type { SmsState } from './smsState'

export function SmsFields({ value, onChange, purpose, disabled }: {
  value: SmsState
  onChange: (value: SmsState) => void
  purpose: 'register' | 'login'
  disabled: boolean
}) {
  const request = useAuthRequest()
  const [deadline, setDeadline] = useState(0)
  const [remaining, setRemaining] = useState(0)
  useEffect(() => {
    if (!deadline) return
    const tick = () => setRemaining(Math.max(0, Math.ceil((deadline - Date.now()) / 1000)))
    tick()
    const timer = window.setInterval(tick, 1000)
    return () => window.clearInterval(timer)
  }, [deadline])
  async function send() {
    const requestedPhone = value.phone
    const result = await request.run(signal => requestSmsCode(requestedPhone, purpose, signal))
    if (result) {
      onChange({ ...value, code: '', challenge: result })
      setDeadline(Date.now() + result.resend_after * 1000)
      setRemaining(result.resend_after)
    }
  }
  return <>
    <div className="border-b border-separator-opaque p-4">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5">
        <label htmlFor="phone" className="col-span-2 text-form-label font-medium text-label">手机号</label>
        <Input name="phone" type="tel" autoComplete="tel-national" inputMode="tel"
          placeholder="11 位手机号" pattern="(\+86)?1[3-9][0-9]{9}" required value={value.phone} disabled={disabled}
          onChange={event => { request.cancel(); onChange({ phone: event.target.value, code: '', challenge: null }) }} variant="grouped" />
        <Button type="button" variant="gray" size="sm" className="whitespace-nowrap" onClick={send}
          disabled={disabled || request.loading || remaining > 0 || !/^(?:\+86)?1[3-9][0-9]{9}$/.test(value.phone)} loading={request.loading}>
          {remaining > 0 ? `${remaining} 秒后可重发` : '发送验证码'}
        </Button>
      </div>
      {value.challenge && <p role="status" className="mt-2 text-body-sm text-label-muted">{value.challenge.delivery_status === 'mock' ? '验证码已生成，未发送真实短信' : '短信已提交'}，请在 {Math.ceil(value.challenge.expires_in / 60)} 分钟内输入验证码。</p>}
      {request.error && <p role="alert" className="mt-2 text-body-sm text-error-label">{request.error}</p>}
    </div>
    <div className="border-b border-separator-opaque p-4">
      <Input name="sms-code" label="验证码" aria-label="验证码" autoComplete="one-time-code" inputMode="numeric"
        pattern="[0-9]{6}" minLength={6} maxLength={6} placeholder="6 位短信验证码" required disabled={disabled}
        value={value.code} onChange={event => onChange({ ...value, code: event.target.value })} variant="grouped" />
    </div>
  </>
}
