import { describe, it, expect, vi, beforeEach } from 'vitest'
import '@/test-effects-mocks'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RegisterPage } from './RegisterPage'
import { register, requestSmsCode, type AuthResponse } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
vi.mock('@/api/auth', () => ({ register: vi.fn(), requestSmsCode: vi.fn(), extractErrorMessage: (e: unknown) => e instanceof Error ? e.message : 'error' }))
const challenge = { challenge_id: 'b'.repeat(32), expires_in: 300, resend_after: 60, delivery_status: 'accepted' as const }
beforeEach(() => { vi.resetAllMocks(); useAuthStore.getState().logout(); vi.mocked(requestSmsCode).mockResolvedValue(challenge) })
function setup() {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}><MemoryRouter initialEntries={['/register']}><Routes><Route path="/register" element={<RegisterPage />} /><Route path="/company/status" element={<h1>公司审核等待</h1>} /></Routes></MemoryRouter></QueryClientProvider>)
  return userEvent.setup()
}
async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('姓名'), '新成员'); await user.type(screen.getByLabelText('手机号'), '13800138000'); await user.click(screen.getByRole('button', { name: '发送验证码' })); await screen.findByText(/短信已提交/); await user.type(screen.getByLabelText('验证码'), '123456')
}
const account: AuthResponse = { access_token: 'new-token', token_type: 'bearer', user: { id: 3, email: null, name: '新成员', role: 'client', created_at: '' } }
describe('phone-first account registration', () => {
  it('requires a password and does not offer company or role enrollment in the account form', () => {
    setup(); expect(screen.getByLabelText('设置密码')).toBeRequired(); expect(screen.getByLabelText('确认密码')).toBeRequired()
    expect(screen.queryByLabelText('申请加入的公司')).not.toBeInTheDocument(); expect(screen.queryByLabelText('角色')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('邮箱')).not.toBeInTheDocument()
  })
  it.each(['client', 'photographer'] as const)('registers a %s account before company application without granting membership', async role => {
    vi.mocked(register).mockResolvedValue({ ...account, user: { ...account.user, role } })
    const user = setup(); await fill(user); await user.type(screen.getByLabelText('设置密码'), 'chosen-password'); await user.type(screen.getByLabelText('确认密码'), 'chosen-password'); await user.click(screen.getByRole('button', { name: '验证并创建账户' }))
    expect(await screen.findByRole('heading', { name: '公司审核等待' })).toBeInTheDocument()
    expect(register).toHaveBeenCalledWith({ phone: '13800138000', code: '123456', challenge_id: challenge.challenge_id, name: '新成员', password: 'chosen-password' }, expect.any(AbortSignal))
    expect(useAuthStore.getState().user).toEqual({ ...account.user, role })
    expect(useAuthStore.getState().token).toBe(account.access_token)
  })
  it('does not submit mismatched passwords', async () => {
    const user=setup(); await fill(user); await user.type(screen.getByLabelText('设置密码'), 'chosen-password'); await user.type(screen.getByLabelText('确认密码'), 'different-password'); await user.click(screen.getByRole('button', {name:'验证并创建账户'}))
    expect(await screen.findByRole('alert')).toHaveTextContent('两次输入的密码不一致'); expect(register).not.toHaveBeenCalled()
  })
  it('keeps API errors without installing a session', async () => {
    vi.mocked(register).mockRejectedValue(new Error('手机号已经绑定'))
    const user=setup(); await fill(user); await user.type(screen.getByLabelText('设置密码'), 'chosen-password'); await user.type(screen.getByLabelText('确认密码'), 'chosen-password'); await user.click(screen.getByRole('button', {name:'验证并创建账户'}))
    expect(await screen.findByRole('alert')).toHaveTextContent('手机号已经绑定'); expect(useAuthStore.getState().token).toBeNull()
  })
  it('rejects an unexpected privileged enrollment response', async () => {
    vi.mocked(register).mockResolvedValue({...account,user:{...account.user,role:'admin'}})
    const user=setup(); await fill(user); await user.type(screen.getByLabelText('设置密码'), 'chosen-password'); await user.type(screen.getByLabelText('确认密码'), 'chosen-password'); await user.click(screen.getByRole('button', {name:'验证并创建账户'}))
    expect(await screen.findByRole('alert')).toHaveTextContent('注册结果不符合基础账户权限'); expect(useAuthStore.getState().token).toBeNull()
    expect(screen.queryByRole('heading', { name: '公司审核等待' })).not.toBeInTheDocument()
  })
  it('rejects an unknown enrollment role without installing a session', async () => {
    vi.mocked(register).mockResolvedValue({ ...account, user: { ...account.user, role: 'company_admin' } } as unknown as AuthResponse)
    const user=setup(); await fill(user); await user.type(screen.getByLabelText('设置密码'), 'chosen-password'); await user.type(screen.getByLabelText('确认密码'), 'chosen-password'); await user.click(screen.getByRole('button', {name:'验证并创建账户'}))
    expect(await screen.findByRole('alert')).toHaveTextContent('注册结果不符合基础账户权限')
    expect(useAuthStore.getState().token).toBeNull()
    expect(screen.queryByRole('heading', { name: '公司审核等待' })).not.toBeInTheDocument()
  })
  it.each([0, -1, 1.5, Number.NaN, Number.POSITIVE_INFINITY, Number.MAX_SAFE_INTEGER + 1])('rejects an invalid account id %s without installing a session', async id => {
    vi.mocked(register).mockResolvedValue({ ...account, user: { ...account.user, id } })
    const user=setup(); await fill(user); await user.type(screen.getByLabelText('设置密码'), 'chosen-password'); await user.type(screen.getByLabelText('确认密码'), 'chosen-password'); await user.click(screen.getByRole('button', {name:'验证并创建账户'}))
    expect(await screen.findByRole('alert')).toHaveTextContent('注册结果不符合基础账户权限')
    expect(useAuthStore.getState().token).toBeNull()
    expect(screen.queryByRole('heading', { name: '公司审核等待' })).not.toBeInTheDocument()
  })
})
