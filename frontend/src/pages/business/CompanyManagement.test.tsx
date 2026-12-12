import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { PlatformCompaniesPage } from './PlatformCompaniesPage'
import { CompanyMembersPage } from './CompanyMembersPage'
import { listPlatformCompanies, reviewCompany, listMembers, reviewMember, updateMemberBookability, updateMemberPhotographer } from '@/api/business'
vi.mock('@/api/business', () => ({ listPlatformCompanies: vi.fn(), reviewCompany: vi.fn(), listMembers: vi.fn(), reviewMember: vi.fn(), updateMemberBookability: vi.fn(), updateMemberPhotographer: vi.fn() }))
vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: () => ({ data: { user: {id:11}, company: { id: 3, name: '本公司' } } }) }))
vi.mock('@/components/Layout', () => ({ Layout: ({ children }: { children: ReactNode }) => <main>{children}</main> }))
const company = { id: 3, name: '测试工作室', description: '人像摄影', contact_phone: null, status: 'pending' as const, founder_user_id: 7, reviewed_at: null, reviewed_by: null, review_reason: null, created_at: '2026-11-02', updated_at: '' }
const member = { id: 9, user_id: 11, company_id: 3, name: '加入摄影师', role: 'staff' as const, status: 'pending' as const, is_bookable: false, created_at: '', approved_at: null }
function setup(content: ReactNode) { render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>{content}</QueryClientProvider></MemoryRouter>); return userEvent.setup() }
beforeEach(() => { vi.resetAllMocks(); vi.mocked(listPlatformCompanies).mockResolvedValue([company]); vi.mocked(listMembers).mockResolvedValue([member]) })
it('sends the observed company status as a CAS condition when approving', async () => { const user = setup(<PlatformCompaniesPage />); await user.click(await screen.findByRole('button', { name: '通过入驻' })); expect(reviewCompany).toHaveBeenCalledWith(3, 'pending', 'approved', undefined) })
it('requires a rejection reason and preserves it in the request', async () => { const user = setup(<PlatformCompaniesPage />); expect(await screen.findByRole('button', { name: '拒绝申请' })).toBeDisabled(); await user.type(screen.getByLabelText('公司 #3 审核说明'), '公司信息不完整'); await user.click(screen.getByRole('button', { name: '拒绝申请' })); expect(reviewCompany).toHaveBeenCalledWith(3, 'pending', 'rejected', '公司信息不完整') })
it('displays a real API review conflict without claiming approval', async () => { vi.mocked(reviewCompany).mockRejectedValue(new Error('公司状态已改变')); const user = setup(<PlatformCompaniesPage />); await user.click(await screen.findByRole('button', { name: '通过入驻' })); expect(await screen.findByRole('alert')).toHaveTextContent('公司状态已改变') })
it('activates a company photographer with an explicit bookable setting', async () => { const user = setup(<CompanyMembersPage />); await user.selectOptions(await screen.findByLabelText('成员 #11 角色'), 'photographer'); await user.click(screen.getByLabelText('允许客户预约')); await user.click(screen.getByRole('button', { name: '激活成员' })); expect(reviewMember).toHaveBeenCalledWith(9, { status: 'active', role: 'photographer', is_bookable: true }) })
it('cannot make a staff member bookable or publicly grant company_admin', async () => { setup(<CompanyMembersPage />); expect(await screen.findByLabelText('允许客户预约')).toBeDisabled(); expect(screen.queryByRole('option', { name: '公司管理员' })).not.toBeInTheDocument() })
it('requires a disabled employee to reapply rather than offering a rejected activation request', async () => { vi.mocked(listMembers).mockResolvedValue([{ ...member, status: 'disabled' }]); setup(<CompanyMembersPage />); expect(await screen.findByText(/重新提交加入申请/)).toBeInTheDocument(); expect(screen.queryByRole('button', { name: '激活成员' })).not.toBeInTheDocument() })

it.each([false, true])('lets an administrator change their own bookability from %s without changing identity', async initial => {
  vi.mocked(listMembers).mockResolvedValue([{ ...member, role: 'company_admin', status: 'active', is_photographer: true, is_bookable: initial }])
  vi.mocked(updateMemberBookability).mockResolvedValue({ ...member, role: 'company_admin', status: 'active', is_photographer: true, is_bookable: !initial })
  const user = setup(<CompanyMembersPage />)
  const checkbox = await screen.findByLabelText('允许客户预约')
  expect(checkbox).toBeEnabled()
  expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '停用成员' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '保存预约设置' })).toBeDisabled()
  await user.click(checkbox)
  await user.click(screen.getByRole('button', { name: '保存预约设置' }))
  expect(updateMemberBookability).toHaveBeenCalledWith(9, !initial)
  expect(reviewMember).not.toHaveBeenCalled()
  expect(await screen.findByRole('status')).toHaveTextContent('成员设置已保存')
})

it('preserves an administrator availability edit after an API error and allows retry', async () => {
  vi.mocked(listMembers).mockResolvedValue([{ ...member, role: 'company_admin', status: 'active', is_photographer: true }])
  vi.mocked(updateMemberBookability).mockRejectedValueOnce(new Error('网络暂不可用'))
  const user = setup(<CompanyMembersPage />)
  await user.click(await screen.findByLabelText('允许客户预约'))
  await user.click(screen.getByRole('button', { name: '保存预约设置' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('网络暂不可用')
  expect(screen.getByLabelText('允许客户预约')).toBeChecked()
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '保存预约设置' })).toBeEnabled()
})

it('does not enable booking for a pending administrator', async () => {
  vi.mocked(listMembers).mockResolvedValue([{ ...member, role: 'company_admin' }])
  setup(<CompanyMembersPage />)
  expect(await screen.findByLabelText('允许客户预约')).toBeDisabled()
  expect(screen.getByRole('button', { name: '保存预约设置' })).toBeDisabled()
})

it('keeps customer bookability disabled until an administrator enables their photographer capability', async () => {
  vi.mocked(listMembers).mockResolvedValue([{...member, role:'company_admin', status:'active', is_photographer:false}])
  vi.mocked(updateMemberPhotographer).mockResolvedValue({...member,role:'company_admin',status:'active',is_photographer:true})
  const user=setup(<CompanyMembersPage />)
  expect(await screen.findByLabelText('允许客户预约')).toBeDisabled()
  expect(screen.getByLabelText('兼任摄影师')).toBeEnabled()
  await user.click(screen.getByLabelText('兼任摄影师'))
  await user.click(screen.getByRole('button',{name:'保存摄影师身份'}))
  expect(updateMemberPhotographer).toHaveBeenCalledWith(9,true)
  expect(updateMemberBookability).not.toHaveBeenCalled(); expect(reviewMember).not.toHaveBeenCalled()
})
