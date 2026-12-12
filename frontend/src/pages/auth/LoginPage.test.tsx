import { describe, it, expect, vi, beforeEach } from 'vitest'
import '@/test-effects-mocks'
import { render, screen, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { LoginPage } from './LoginPage'
import { login, requestSmsCode, type AuthResponse } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import { loginBusiness } from '@/api/business'
vi.mock('@/api/business', () => ({ loginBusiness: vi.fn() }))
vi.mock('@/api/auth', () => ({ login: vi.fn(), requestSmsCode: vi.fn(), extractErrorMessage: (e: unknown) => e instanceof Error ? e.message : 'error' }))
const challenge = { challenge_id: 'a'.repeat(32), expires_in: 300, resend_after: 60, delivery_status: 'accepted' as const }
const account = (role: 'client' | 'photographer' | 'admin' = 'photographer'): AuthResponse => ({ access_token: 'token', token_type: 'bearer', user: { id: 1, email: null, name: '成员', role, created_at: '' } })
beforeEach(() => { vi.resetAllMocks(); useAuthStore.getState().logout(); vi.mocked(requestSmsCode).mockResolvedValue(challenge) })
function setup() {
  const view = render(<MemoryRouter initialEntries={['/login']}><Routes>
    <Route path="/login" element={<LoginPage />} /><Route path="/company/status" element={<h1>公司申请入口</h1>} /><Route path="/platform/companies" element={<h1>公司审核</h1>} /><Route path="/dashboard" element={<h1>摄影师工作台</h1>} />
  </Routes></MemoryRouter>)
  return { user: userEvent.setup(), ...view }
}
async function sms(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('手机号'), '13800138000')
  await user.click(screen.getByRole('button', { name: '发送验证码' }))
  await screen.findByText(/短信已提交/)
  await user.type(screen.getByLabelText('验证码'), '123456')
}
describe('unified authentication', () => {
  it('defaults to SMS with one Beam and no Metal; no password is needed', async () => {
    setup()
    expect(screen.getByLabelText('手机号')).toBeRequired()
    expect(screen.getByLabelText('验证码')).toHaveAttribute('autocomplete', 'one-time-code')
    expect(screen.queryByLabelText('密码')).not.toBeInTheDocument()
    expect(await screen.findByTestId('beam-renderer')).toHaveAttribute('data-color', 'mono')
    expect(screen.queryByTestId('metal-renderer')).not.toBeInTheDocument()
  })
  it('requests a login OTP, then sends its ID to business authentication', async () => {
    vi.mocked(loginBusiness).mockResolvedValue(account())
    const { user } = setup(); await sms(user)
    expect(requestSmsCode).toHaveBeenCalledWith('13800138000', 'login', expect.any(AbortSignal))
    expect(screen.getByRole('button', { name: /秒后可重发/ })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: '登录' }))
    expect(await screen.findByRole('heading', { name: '摄影师工作台' })).toBeInTheDocument()
    expect(loginBusiness).toHaveBeenCalledWith({ phone: '13800138000', code: '123456', challenge_id: challenge.challenge_id }, expect.any(AbortSignal))
    expect(useAuthStore.getState().user?.email).toBeNull()
  })
  it.each(['photographer', 'admin'] as const)('retains controlled %s password login', async role => {
    vi.mocked(login).mockResolvedValue(account(role))
    const { user } = setup(); await user.click(screen.getByRole('button', { name: '密码登录' }))
    await user.type(screen.getByLabelText('手机号或登录邮箱'), 'old@example.com'); await user.type(screen.getByLabelText('密码'), 'password123'); await user.keyboard('{Enter}')
    expect(await screen.findByRole('heading', { name: role === 'admin' ? '公司审核' : '摄影师工作台' })).toBeInTheDocument()
    expect(login).toHaveBeenCalledWith({ identifier: 'old@example.com', password: 'password123' }, expect.any(AbortSignal))
  })
  it('offers SMS and password sign-in without a legacy account migration entry', async () => {
    const { user } = setup()
    expect(screen.queryByRole('button', { name: '关联旧账号' })).not.toBeInTheDocument()
    expect(screen.queryByText(/旧账户迁移|历史账号认领/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '密码登录' }))
    expect(screen.getByLabelText('手机号或登录邮箱')).toBeRequired()
    expect(screen.queryByRole('button', { name: '关联旧账号' })).not.toBeInTheDocument()
    expect(screen.queryByText(/同时验证旧账号密码/)).not.toBeInTheDocument()
  })
  it('keeps OTP failure and retries in the current form without discarding the input', async () => {
    vi.mocked(loginBusiness).mockRejectedValue(new Error('验证码无效或已过期'))
    const { user } = setup(); await sms(user); await user.click(screen.getByRole('button', { name: '登录' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('验证码无效或已过期')
    expect(screen.getByLabelText('手机号')).toHaveValue('13800138000'); expect(screen.getByRole('button', { name: '登录' })).toBeEnabled()
  })
  it('invalidates the challenge when the phone changes', async () => {
    const { user } = setup(); await sms(user); await user.clear(screen.getByLabelText('手机号')); await user.type(screen.getByLabelText('手机号'), '13900139000'); await user.type(screen.getByLabelText('验证码'), '123456')
    await user.click(screen.getByRole('button', { name: '登录' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('请先获取'); expect(loginBusiness).not.toHaveBeenCalled()
  })
  it('ignores a late login response after unmount and aborts its signal', async () => {
    let resolve!: (data: AuthResponse) => void
    vi.mocked(loginBusiness).mockReturnValue(new Promise(done => { resolve = done }))
    const { user, unmount } = setup(); await sms(user); await user.click(screen.getByRole('button', { name: '登录' }))
    const signal = vi.mocked(loginBusiness).mock.calls[0][1]!
    unmount(); expect(signal.aborted).toBe(true)
    await act(async () => resolve(account()))
    expect(useAuthStore.getState().token).toBeNull()
  })
  it('routes a base phone account to company application instead of a business dashboard', async () => {
    vi.mocked(loginBusiness).mockResolvedValue(account('client'))
    const { user } = setup(); await sms(user); await user.click(screen.getByRole('button', { name: '登录' }))
    expect(await screen.findByRole('heading', { name: '公司申请入口' })).toBeInTheDocument()
    expect(useAuthStore.getState().user?.role).toBe('client')
  })
})
