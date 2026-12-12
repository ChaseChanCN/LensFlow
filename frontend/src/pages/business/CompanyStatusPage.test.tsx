import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { CompanyStatusPage } from './CompanyStatusPage'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { joinCompany, createCompany, searchCompanies, type BusinessSession } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/api/business', async original => ({ ...await original<typeof import('@/api/business')>(), joinCompany: vi.fn(), createCompany: vi.fn(), searchCompanies: vi.fn() }))
const user = { id: 7, name: '成员', role: 'photographer' as const, email: null, created_at: '' }
const company = { id: 3, name: '光影工作室', description: null, contact_phone: null, status: 'approved' as const, founder_user_id: 7, reviewed_by: null, reviewed_at: null, review_reason: null, created_at: '', updated_at: '' }
const member = { id: 9, user_id: 7, company_id: 3, name: '成员', role: 'company_admin' as const, status: 'active' as const, is_bookable: false, approved_at: null, created_at: '' }
function show(session: BusinessSession, extra = {}) {
  vi.mocked(useBusinessSession).mockReturnValue({ data: session, isPending: false, isError: false, isFetching: false, refetch: vi.fn().mockResolvedValue({ data: session }), ...extra } as unknown as ReturnType<typeof useBusinessSession>)
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter><CompanyStatusPage /></MemoryRouter></QueryClientProvider>)
  return userEvent.setup()
}
beforeEach(() => { vi.clearAllMocks(); useAuthStore.getState().setSession(user, 'test-only'); vi.mocked(searchCompanies).mockResolvedValue([company]) })
it('gives a new member two explained choices with no review refresh competing with submission', async () => {
  const click = show({ user, company:null, membership:null, legacy_access_available:false })
  expect(screen.getByRole('heading',{name:'尚未关联企业'})).toBeInTheDocument()
  expect(screen.queryByRole('button',{name:'刷新审核状态'})).not.toBeInTheDocument()
  expect(screen.queryByText('业务管理')).not.toBeInTheDocument()
  await click.click(screen.getByRole('button',{name:/^创建新公司/}))
  expect(screen.getByLabelText('公司 / 工作室名称')).toBeInTheDocument()
})
it('shows company pending summary and platform reviewer without a second application', () => {
  show({user,company:{...company,status:'pending'},membership:{...member,status:'pending'},legacy_access_available:false})
  expect(screen.getByRole('heading',{name:'企业入驻申请待审核'})).toBeInTheDocument()
  expect(screen.getByText(/由 LensFlow 平台审核/)).toBeInTheDocument()
  expect(screen.queryByRole('button',{name:'提交公司申请'})).not.toBeInTheDocument()
})
it('names the company administrator as reviewer for pending joining', () => {
  show({user,company,membership:{...member,role:'staff',status:'pending'},legacy_access_available:false})
  expect(screen.getByRole('heading',{name:'加入企业申请待审核'})).toBeInTheDocument()
  expect(screen.getByText(/公司管理员审核加入申请/)).toBeInTheDocument()
})
it('keeps rejected founder resubmission on its original company API', async () => {
  const click=show({user,company:{...company,status:'rejected',review_reason:'补充公司资料'},membership:{...member,status:'rejected'},legacy_access_available:false})
  expect(screen.getByText('公司审核说明：补充公司资料')).toBeInTheDocument()
  await click.click(screen.getByRole('button',{name:'提交公司申请'}))
  expect(createCompany).toHaveBeenCalledWith(expect.objectContaining({name:'光影工作室'}),true)
})
it('does not invent a member rejection reason from an approved company review', () => {
  show({user,company:{...company,review_reason:'平台的旧审核信息'},membership:{...member,role:'staff',status:'rejected'},legacy_access_available:false})
  expect(screen.getByText(/接口未提供成员拒绝原因/)).toBeInTheDocument()
  expect(screen.queryByText(/平台的旧审核信息/)).not.toBeInTheDocument()
})
it('does not offer reapplication to bypass a suspended company', () => {
  show({user,company:{...company,status:'suspended'},membership:{...member,status:'disabled'},legacy_access_available:false})
  expect(screen.getByRole('heading',{name:'企业业务访问已暂停'})).toBeInTheDocument()
  expect(screen.queryByRole('button',{name:'提交公司申请'})).not.toBeInTheDocument()
})
it('keeps active company details readonly and independent from bookability', () => {
  show({user,company,membership:{...member,is_bookable:true},legacy_access_available:false})
  expect(screen.getByRole('link',{name:'进入企业工作台 →'})).toHaveAttribute('href','/dashboard')
  expect(screen.getByText('公司管理员 · 已开放客户预约')).toBeInTheDocument()
  expect(screen.queryByRole('button',{name:'提交公司申请'})).not.toBeInTheDocument()
})
it('keeps own historical access secondary without business navigation', () => {
  show({user,company:null,membership:null,legacy_access_available:true})
  expect(screen.getByRole('link',{name:'查看历史订单 →'})).toHaveAttribute('href','/orders')
  expect(screen.queryByText('业务管理')).not.toBeInTheDocument()
})
it('locks an unknown submission result to read-only recovery instead of duplicate posts', async () => {
  vi.mocked(joinCompany).mockRejectedValue(new Error('network lost'))
  const click=show({user,company:null,membership:null,legacy_access_available:false})
  await click.selectOptions(await screen.findByLabelText('申请加入的公司'),'3')
  await click.click(screen.getByRole('button',{name:'提交公司申请'}))
  expect(await screen.findByRole('heading',{name:'需要核实申请结果'})).toBeInTheDocument()
  expect(joinCompany).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('button',{name:'提交公司申请'})).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'刷新审核状态'})).toBeInTheDocument()
})
