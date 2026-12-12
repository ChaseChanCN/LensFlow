import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { getLoginEmail, requestLoginEmail, verifyLoginEmail, unbindLoginEmail, type SmsChallenge, type LoginEmailStatus } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import { Layout } from '@/components/Layout'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { Button, ErrorState, Input, LoadingState } from '@/components/ui'
import { useAuthRequest } from './useAuthRequest'
import { InitialPasswordSection } from './InitialPasswordSection'

export function AccountSecurityPage() {
  const userId = useAuthStore(state => state.user?.id)
  const token = useAuthStore(state => state.token)
  return <AccountSecurityContent key={`${userId}:${token}`} />
}

function AccountSecurityContent() {
  const user = useAuthStore(state => state.user)
  const token = useAuthStore(state => state.token)
  const queryClient = useQueryClient()
  const queryKey = ['login-email', user?.id, token] as const
  const query = useQuery({ queryKey, queryFn: ({ signal }) => getLoginEmail(signal), retry: false })
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [challenge, setChallenge] = useState<SmsChallenge | null>(null)
  const [notice, setNotice] = useState('')
  const { run, cancel, error, loading } = useAuthRequest()
  const accept = (status: LoginEmailStatus, message: string) => {
    queryClient.setQueryData(queryKey, status)
    const current = useAuthStore.getState()
    if (current.user && current.token === token && current.user.id === user?.id) current.setUser({ ...current.user, email: status.email })
    setChallenge(null); setCode(''); setPassword(''); setEmail(''); setNotice(message)
  }
  const send = async (event: React.FormEvent) => {
    event.preventDefault(); setNotice('')
    const result = await run(signal => requestLoginEmail(email.trim(), password, signal))
    if (result) {
      setChallenge(result); setCode('')
      setNotice(result.delivery_status === 'mock' ? '邮箱验证码已生成，未发送真实邮件。' : '验证邮件已提交，请输入该邮箱收到的验证码。')
    }
  }
  const verify = async (event: React.FormEvent) => {
    event.preventDefault(); if (!challenge) return
    setNotice('')
    const result = await run(signal => verifyLoginEmail(challenge.challenge_id, code, password, signal))
    if (result) accept(result, '登录邮箱已验证，可与手机号登录同一账户。')
  }
  const remove = async () => {
    setNotice('')
    const result = await run(signal => unbindLoginEmail(password, signal))
    if (result) accept(result, '登录邮箱已解绑，仍可使用手机号登录。')
  }
  return <Layout><div className="workspace-redesign-page mx-auto max-w-2xl space-y-4">
    <WorkspaceHeader title="账户安全" description="管理登录密码和邮箱" />
    <InitialPasswordSection />
    {query.isPending ? <LoadingState label="正在核验登录邮箱" /> : query.isError ? <ErrorState title="登录邮箱状态读取失败" onRetry={() => { void query.refetch() }} /> : <section className="space-y-4 rounded-[16px] bg-system-bg p-4 sm:p-6" aria-labelledby="login-email-heading">
      <div><h2 id="login-email-heading" className="font-semibold">登录邮箱</h2><p className="mt-2 text-label-muted">{query.data.verified ? query.data.email + ' · 已验证' : '尚未绑定已验证的登录邮箱'}</p></div>
      {!query.data.delivery_available && <p role="status" className="text-body-sm text-label-muted">邮箱验证服务尚未开通，暂时无法添加或更换登录邮箱。</p>}
      {error && <p role="alert" className="text-error-label">{error}</p>}
      {notice && <p role="status" className="text-body-sm text-label-muted">{notice}</p>}
      <Input label="当前账户密码" aria-label="当前账户密码" type="password" autoComplete="current-password" maxLength={128} value={password} onChange={event => setPassword(event.target.value)} disabled={loading} required />
      <form className="space-y-4" onSubmit={send}><Input label={query.data.verified ? '新的登录邮箱' : '登录邮箱地址'} aria-label="登录邮箱地址" type="email" autoComplete="email" maxLength={255} disabled={loading || !query.data.delivery_available} value={email} onChange={event => { cancel(); setEmail(event.target.value); setChallenge(null); setCode(''); setNotice('') }} required />
        <Button type="submit" disabled={loading || !query.data.delivery_available || !password || !email || !!challenge} loading={loading && !challenge}>{query.data.verified ? '验证新邮箱' : '发送邮箱验证码'}</Button>
      </form>
      {challenge && <form className="space-y-4" onSubmit={verify}><Input label="邮箱验证码" aria-label="邮箱验证码" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoComplete="one-time-code" value={code} onChange={event => setCode(event.target.value.replace(/[^0-9]/g, ''))} disabled={loading} required /><div className="flex flex-wrap gap-2"><Button type="submit" disabled={loading || code.length !== 6 || !password}>确认绑定</Button><Button type="button" variant="gray" disabled={loading} onClick={() => { cancel(); setChallenge(null); setCode(''); setNotice('') }}>重新填写邮箱</Button></div></form>}
      {query.data.verified && <div className="border-t border-separator-opaque pt-4"><Button variant="gray" disabled={loading || !password} onClick={() => { void remove() }}>解绑登录邮箱</Button><p className="mt-2 text-body-sm text-label-muted">更换或解绑需要当前密码。邮箱验证完成前，现有登录邮箱保持有效。</p></div>}
    </section>}
  </div></Layout>
}
