import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { getPasswordStatus, requestInitializationCode, initializePassword, type InitializationChallenge, type PasswordStatus } from '@/api/passwordInitialization'
import { useAuthStore } from '@/stores/auth'
import { Button, ErrorState, Input, LoadingState } from '@/components/ui'
import { useAuthRequest } from './useAuthRequest'

export function InitialPasswordSection() {
  const userId = useAuthStore(state => state.user?.id)
  const token = useAuthStore(state => state.token)
  return <InitialPasswordContent key={`${userId}:${token}`} />
}

function InitialPasswordContent() {
  const userId = useAuthStore(state => state.user?.id)
  const token = useAuthStore(state => state.token)
  const queryClient = useQueryClient()
  const queryKey = ['initial-password', userId, token] as const
  const status = useQuery({ queryKey, queryFn: ({ signal }) => getPasswordStatus(signal), retry: false })
  const [challenge, setChallenge] = useState<InitializationChallenge | null>(null)
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [notice, setNotice] = useState('')
  const { run, loading, error, setError } = useAuthRequest()
  useEffect(() => {
    if (!cooldown) return
    const timer = window.setInterval(() => setCooldown(value => Math.max(0, value - 1)), 1000)
    return () => window.clearInterval(timer)
  }, [cooldown])

  const send = async () => {
    if (loading || cooldown) return
    const result = await run(requestInitializationCode)
    if (result) {
      setChallenge(result); setCode(''); setCooldown(result.resend_after)
      setNotice(result.delivery_status === 'unknown'
        ? '短信发送结果未确认，可能已送达。若已收到，请填写本次验证码；系统不会自动重发。'
        : result.delivery_status === 'mock'
          ? '验证码已生成，未发送真实短信。'
          : '验证码已提交至你的账户手机号，请填写收到的验证码。')
    }
  }
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!challenge || loading) return
    if (password !== confirmation) { setError('两次输入的密码不一致'); return }
    if (password.length < 8 || new TextEncoder().encode(password).length > 72 || password.includes('\0')) {
      setError('密码至少 8 个字符，最多 72 个 UTF-8 字节，不能包含空字符'); return
    }
    const result = await run(signal => initializePassword({ challenge_id: challenge.challenge_id, action_proof: challenge.action_proof,
      code, new_password: password, confirm_password: confirmation }, signal))
    if (result?.initialized) {
      setChallenge(null); setCode(''); setPassword(''); setConfirmation('')
      queryClient.setQueryData<PasswordStatus>(queryKey, previous => previous ? { ...previous, has_password: true, can_initialize: false } : previous)
      setNotice('登录密码已设置。可退出后使用同一手机号和新密码登录。')
    }
  }
  return <section className="space-y-4 rounded-[16px] bg-system-bg p-4 sm:p-6" aria-labelledby="initial-password-heading">
    <h2 id="initial-password-heading" className="font-semibold">登录密码</h2>
    {status.isPending ? <LoadingState label="正在核验登录密码状态" /> : status.isError
      ? <ErrorState title="登录密码状态读取失败" onRetry={() => { void status.refetch() }} />
      : <>
        {status.data.has_password ? <p className="text-body-sm text-label-muted">已设置登录密码，可使用手机号与密码登录。</p>
          : !status.data.can_initialize ? <p role="status" className="text-body-sm text-label-muted">当前账户尚不满足首次设密条件，请先完成可信手机号验证。</p>
            : <>
              <p className="text-body-sm text-label-muted">验证手机号 {status.data.masked_phone} 后可首次设置密码。</p>
              {!status.data.sms_available && <p role="status" className="text-body-sm text-label-muted">短信验证当前不可用，请在获准认证时段内重试。</p>}
              <Button type="button" disabled={loading || !status.data.sms_available || cooldown > 0} loading={loading && !challenge} onClick={() => { void send() }}>{cooldown ? `${cooldown} 秒后可重发` : challenge ? '重新获取设密验证码' : '获取设密验证码'}</Button>
              {challenge && <form className="space-y-4" onSubmit={submit}>
                <Input label="设密短信验证码" aria-label="设密短信验证码" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={code} onChange={event => setCode(event.target.value.replace(/[^0-9]/g, ''))} disabled={loading} required />
                <Input label="首次设置登录密码" aria-label="首次设置登录密码" type="password" autoComplete="new-password" minLength={8} maxLength={72} value={password} onChange={event => setPassword(event.target.value)} disabled={loading} required />
                <Input label="确认首次登录密码" aria-label="确认首次登录密码" type="password" autoComplete="new-password" minLength={8} maxLength={72} value={confirmation} onChange={event => setConfirmation(event.target.value)} disabled={loading} required />
                <p className="text-body-sm text-label-muted">至少 8 个字符，最多 72 个 UTF-8 字节。请本人填写，不要向他人提供验证码或密码。</p>
                <Button type="submit" disabled={loading || code.length !== 6 || !password || !confirmation} loading={loading}>确认首次设置密码</Button>
              </form>}
            </>}
      </>}
    {error && <p role="alert" className="text-error-label">{error}</p>}
    {notice && <p role="status" className="text-body-sm text-label-muted">{notice}</p>}
  </section>
}
