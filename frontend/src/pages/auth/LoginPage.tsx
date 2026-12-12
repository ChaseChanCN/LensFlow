import { useState } from 'react'
import { useNavigate, Link, useSearchParams } from 'react-router-dom'
import { safeBusinessReturn } from '@/utils/businessNavigation'
import { login } from '@/api/auth'
import { loginBusiness } from '@/api/business'
import { SmsFields } from './SmsFields'
import { emptySms } from './smsState'
import { useAuthRequest } from './useAuthRequest'
import { useAuthStore } from '@/stores/auth'
import { Button, Input } from '@/components/ui'
import { BeamSurface } from '@/components/effects/EffectSurfaces'
import { PublicShell } from '@/components/material/PublicShell'

export function LoginPage() {
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const { setSession } = useAuthStore()
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [mode, setMode] = useState<'sms' | 'password'>('sms')
  const [sms, setSms] = useState(emptySms)
  const { run, cancel, error, loading, setError } = useAuthRequest()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (loading) return
    if (mode !== 'password' && !sms.challenge) {
      setError('请先获取本次手机号的短信验证码')
      return
    }
    const data = await run(signal => mode === 'password'
      ? login({ identifier: identifier.trim(), password }, signal)
      : loginBusiness({ phone: sms.phone, code: sms.code, challenge_id: sms.challenge!.challenge_id }, signal))
    if (data) {
      setSession(data.user, data.access_token)
      navigate(data.user.role === 'admin' ? '/platform/companies' : data.user.role === 'client' ? '/company/status' : safeBusinessReturn(search.get('returnTo'), '/dashboard'))
    }
  }

  return (
    <PublicShell><main className="material-auth">
      <section className="material-login-panel" aria-labelledby="login-heading">
        <h1 id="login-heading">登录工作台</h1>
        <p className="material-login-description">短信登录使用手机号，密码登录也支持已验证邮箱。</p>

        {error && (
          <div id="login-error" role="alert" className="mb-4 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">
            {error}
          </div>
        )}

        <div role="group" aria-label="登录方式" className="mb-4 flex flex-wrap gap-2">
          {([['sms', '短信登录'], ['password', '密码登录']] as const).map(([key, label]) => <Button key={key} type="button" size="sm" variant={mode === key ? 'tinted' : 'plain'} aria-pressed={mode === key} onClick={() => { cancel(); setMode(key); setSms(emptySms); setPassword('') }}>{label}</Button>)}
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="material-login-fields overflow-hidden rounded-card bg-system-bg shadow-card">
            {mode !== 'password' && <SmsFields key={mode} value={sms} onChange={setSms} purpose="login" disabled={loading} />}
            {mode !== 'sms' && <>
            <div className="border-b border-separator-opaque p-4">
              <label htmlFor="identifier" className="material-field-label">手机号或登录邮箱</label>
              <Input
                variant="grouped"
                name="identifier"
                id="identifier"
                disabled={loading}
                aria-label="手机号或登录邮箱"
                autoComplete="username"
                aria-describedby={error ? 'login-error' : undefined}
                type="text"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="手机号或已验证邮箱"
                required
              />
            </div>
            <div className="p-4">
              <label htmlFor="password" className="material-field-label">密码</label>
              <Input
                variant="grouped"
                name="password"
                id="password"
                disabled={loading}
                aria-label="密码"
                autoComplete="current-password"
                aria-describedby={error ? 'login-error' : undefined}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="输入你的密码"
                required
              />
            </div>
            </>}
          </div>
          <BeamSurface radius={999}><Button type="submit" fullWidth size="lg" loading={loading} className="material-primary-button">
            登录
          </Button></BeamSurface>
        </form>

        <p className="mt-6 text-center text-body-sm text-label-muted">
          没有账号？
          <Link to="/register" className="ml-1 rounded-full font-medium text-action-primary-strong hover:text-action-primary-pressed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-action-primary-strong">
            注册
          </Link>
        </p>
      </section>
    </main></PublicShell>
  )
}
