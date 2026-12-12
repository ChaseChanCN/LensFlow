import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { register } from '@/api/auth'
import { SmsFields } from './SmsFields'
import { emptySms } from './smsState'
import { useAuthRequest } from './useAuthRequest'
import { useAuthStore } from '@/stores/auth'
import { Button, Input } from '@/components/ui'
import { PublicShell } from '@/components/material/PublicShell'

export function RegisterPage() {
  const navigate = useNavigate()
  const { setSession } = useAuthStore()
  const [name, setName] = useState('')
  const [sms, setSms] = useState(emptySms)
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const { run, error, loading, setError } = useAuthRequest()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (loading) return
    if (!sms.challenge) {
      setError('请先获取本次手机号的短信验证码')
      return
    }
    if (password !== confirmation) { setError('两次输入的密码不一致'); return }
    const data = await run(signal => register({ phone: sms.phone, challenge_id: sms.challenge!.challenge_id, code: sms.code, name: name.trim(), password }, signal))
    if (data) {
      if (!data.user || !Number.isSafeInteger(data.user.id) || data.user.id <= 0
        || !['client', 'photographer'].includes(data.user.role)) {
        setError('注册结果不符合基础账户权限，请联系平台核验')
        return
      }
      setSession(data.user, data.access_token)
      navigate('/company/status')
    }
  }

  return (
    <PublicShell><main className="material-auth">
      <section className="material-login-panel" aria-labelledby="register-heading">
        <h1 id="register-heading">创建 LensFlow 账户</h1>
        <p className="material-login-description">验证中国大陆手机号并设置密码。注册后可申请创建或加入工作室。</p>

        {error && (
          <div role="alert" id="register-error" className="mb-4 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="overflow-hidden rounded-card bg-system-bg shadow-card">
            <div className="border-b border-separator-opaque p-4">
              <Input
                type="text"
                disabled={loading} maxLength={100} name="name" label="姓名" aria-label="姓名" autoComplete="name" aria-describedby={error ? 'register-error' : undefined}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="姓名"
                required
                variant="grouped"
              />
            </div>
            <SmsFields value={sms} onChange={setSms} purpose="register" disabled={loading} />
            <div className="border-t border-separator-opaque p-4"><Input type="password" name="password" label="设置密码" aria-label="设置密码" autoComplete="new-password" minLength={8} maxLength={128} disabled={loading} value={password} onChange={event => setPassword(event.target.value)} required variant="grouped" /></div>
            <div className="border-t border-separator-opaque p-4"><Input type="password" name="confirm-password" label="确认密码" aria-label="确认密码" autoComplete="new-password" minLength={8} maxLength={128} disabled={loading} value={confirmation} onChange={event => setConfirmation(event.target.value)} required variant="grouped" /></div>
          </div>
          <Button className="material-primary-button" effect="beam" type="submit" fullWidth size="lg" loading={loading}>
            验证并创建账户
          </Button>
        </form>

        <p className="mt-6 text-center text-body-sm text-label-muted">
          已有账号？
          <Link to="/login" className="ml-1 font-medium text-action-primary-strong hover:text-action-primary-pressed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-action-primary-strong">
            登录
          </Link>
        </p>
      </section>
    </main></PublicShell>
  )
}
