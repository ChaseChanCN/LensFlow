import { beforeEach, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { AccountSecurityPage } from './AccountSecurityPage'
import { getLoginEmail, requestLoginEmail, verifyLoginEmail, unbindLoginEmail } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
vi.mock('@/components/Layout', () => ({ Layout: ({children}: {children:ReactNode}) => <main>{children}</main> }))
vi.mock('./InitialPasswordSection', () => ({ InitialPasswordSection: () => <section aria-label="首次设密独立模块" /> }))
vi.mock('@/api/auth', () => ({ getLoginEmail:vi.fn(), requestLoginEmail:vi.fn(), verifyLoginEmail:vi.fn(), unbindLoginEmail:vi.fn(), extractErrorMessage:(error:unknown) => error instanceof Error ? error.message : 'error' }))
const unbound={email:null,verified:false,verified_at:null,delivery_available:true}
beforeEach(() => { vi.resetAllMocks(); useAuthStore.getState().setSession({id:8,name:'成员',role:'photographer',email:null,created_at:''},'account-token'); vi.mocked(getLoginEmail).mockResolvedValue(unbound) })
function setup() { render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><AccountSecurityPage /></QueryClientProvider>);return userEvent.setup() }
it('fails closed when email delivery is unavailable', async () => {
  vi.mocked(getLoginEmail).mockResolvedValue({...unbound,delivery_available:false})
  setup(); expect(await screen.findByText(/邮箱验证服务尚未开通/)).toBeInTheDocument()
  expect(screen.getByLabelText('登录邮箱地址')).toBeDisabled();expect(screen.getByRole('button',{name:'发送邮箱验证码'})).toBeDisabled()
})
it('sends and verifies ownership with current password before enabling email login', async () => {
  vi.mocked(requestLoginEmail).mockResolvedValue({challenge_id:'a'.repeat(32),expires_in:300,resend_after:60,delivery_status:'mock'})
  vi.mocked(verifyLoginEmail).mockResolvedValue({email:'verified@example.com',verified:true,verified_at:'2026-11-08',delivery_available:true})
  const user=setup(); await user.type(await screen.findByLabelText('当前账户密码'),'chosen-password');await user.type(screen.getByLabelText('登录邮箱地址'),'verified@example.com');await user.click(screen.getByRole('button',{name:'发送邮箱验证码'}))
  expect(await screen.findByText(/未发送真实邮件/)).toBeInTheDocument();expect(useAuthStore.getState().user?.email).toBeNull()
  await user.type(screen.getByLabelText('邮箱验证码'),'123456');await user.click(screen.getByRole('button',{name:'确认绑定'}))
  expect(await screen.findByText('verified@example.com · 已验证')).toBeInTheDocument()
  expect(verifyLoginEmail).toHaveBeenCalledWith('a'.repeat(32),'123456','chosen-password',expect.any(AbortSignal))
  expect(useAuthStore.getState().user?.id).toBe(8);expect(useAuthStore.getState().user?.email).toBe('verified@example.com')
})
it('preserves the current verified binding after a failed replacement request', async () => {
  vi.mocked(getLoginEmail).mockResolvedValue({email:'current@example.com',verified:true,verified_at:'2026-11-08',delivery_available:true})
  vi.mocked(requestLoginEmail).mockRejectedValue(new Error('邮件发送结果尚未确认'))
  const user=setup();await user.type(await screen.findByLabelText('当前账户密码'),'chosen-password');await user.type(screen.getByLabelText('登录邮箱地址'),'new@example.com');await user.click(screen.getByRole('button',{name:'验证新邮箱'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('邮件发送结果尚未确认');expect(screen.getByText('current@example.com · 已验证')).toBeInTheDocument();expect(verifyLoginEmail).not.toHaveBeenCalled()
})
it('requires current password for unbinding and keeps the stable user ID', async () => {
  vi.mocked(getLoginEmail).mockResolvedValue({email:'current@example.com',verified:true,verified_at:'2026-11-08',delivery_available:false});vi.mocked(unbindLoginEmail).mockResolvedValue({...unbound,delivery_available:false})
  const user=setup();const remove=await screen.findByRole('button',{name:'解绑登录邮箱'});expect(remove).toBeDisabled()
  await user.type(screen.getByLabelText('当前账户密码'),'chosen-password');await user.click(remove)
  expect(await screen.findByText(/仍可使用手机号登录/)).toBeInTheDocument();expect(unbindLoginEmail).toHaveBeenCalledWith('chosen-password',expect.any(AbortSignal));expect(useAuthStore.getState().user?.id).toBe(8)
})
it('ignores a verification response after switching the authenticated account', async () => {
  let resolveVerification!: (status: Awaited<ReturnType<typeof getLoginEmail>>) => void
  vi.mocked(requestLoginEmail).mockResolvedValue({challenge_id:'a'.repeat(32),expires_in:300,resend_after:60,delivery_status:'mock'})
  vi.mocked(verifyLoginEmail).mockImplementation(() => new Promise(resolve => { resolveVerification=resolve }))
  const user=setup()
  await user.type(await screen.findByLabelText('当前账户密码'),'chosen-password')
  await user.type(screen.getByLabelText('登录邮箱地址'),'old-account@example.com')
  await user.click(screen.getByRole('button',{name:'发送邮箱验证码'}))
  await user.type(await screen.findByLabelText('邮箱验证码'),'123456')
  await user.click(screen.getByRole('button',{name:'确认绑定'}))
  await waitFor(() => expect(verifyLoginEmail).toHaveBeenCalled())
  const signal=vi.mocked(verifyLoginEmail).mock.calls[0][3] as AbortSignal
  act(() => { useAuthStore.getState().setSession({id:9,name:'另一成员',role:'photographer',email:null,created_at:''},'other-token') })
  await act(async () => { resolveVerification({...unbound,email:'old-account@example.com',verified:true}); await Promise.resolve() })
  expect(signal.aborted).toBe(true)
  expect(useAuthStore.getState().user?.id).toBe(9)
  expect(useAuthStore.getState().user?.email).toBeNull()
  expect(await screen.findByText('尚未绑定已验证的登录邮箱')).toBeInTheDocument()
  expect(screen.queryByText('old-account@example.com · 已验证')).not.toBeInTheDocument()
})
