import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import type { ReactNode } from 'react'
import { BusinessRoute } from './BusinessRoute'
import { useBusinessSession } from './useBusinessSession'
import { useAuthStore } from '@/stores/auth'
import type { BusinessSession } from '@/api/business'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { getOrder } from '@/api/orders'
vi.mock('./useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/api/orders', () => ({ getOrder: vi.fn() }))
vi.mock('@/components/ProtectedRoute', () => ({ ProtectedRoute: ({ children }: { children: ReactNode }) => <>{children}</> }))
const user = { id: 8, name: '企业成员', role: 'photographer' as const, email: null, created_at: '' }
const company = { id: 3, name: '摄影公司', description: null, contact_phone: null, status: 'approved' as const, founder_user_id: 7, reviewed_at: null, reviewed_by: null, review_reason: null, created_at: '', updated_at: '' }
const member = { id: 8, user_id: 8, company_id: 3, name: '企业成员', role: 'photographer' as const, status: 'active' as const, is_photographer: true, is_bookable: true, created_at: '', approved_at: null }
function state(data: BusinessSession = { user, company, membership: member, legacy_access_available: false }, extras = {}) {
  vi.mocked(useBusinessSession).mockReturnValue({ data, isPending: false, isError: false, refetch: vi.fn(), ...extras } as unknown as ReturnType<typeof useBusinessSession>)
}
beforeEach(() => { vi.mocked(getOrder).mockReset(); useAuthStore.getState().setSession(user, 'test-session'); state() })
function setup(props: { mode?: 'workspace' | 'onboarding' | 'platform' | 'members'; write?: boolean } = {}, path = '/target') {
  const content = <BusinessRoute {...props}><h1>私有企业内容</h1></BusinessRoute>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}><MemoryRouter initialEntries={[path]}><Routes><Route path="/target" element={content} /><Route path="/orders/:id/upload" element={content} /><Route path="/company/status" element={<h1>等待公司审核</h1>} /><Route path="/platform/companies" element={<h1>平台审核工作台</h1>} /><Route path="/dashboard" element={<h1>企业首页</h1>} /></Routes></MemoryRouter></QueryClientProvider>)
}
it('does not mount business data for an unapproved member', () => { state({ user, company, membership: { ...member, status: 'pending' }, legacy_access_available: false }); setup(); expect(screen.getByRole('heading', { name: '等待公司审核' })).toBeInTheDocument(); expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument() })
it('does not mount business data for a suspended company', () => { state({ user, company: { ...company, status: 'suspended' }, membership: member, legacy_access_available: false }); setup(); expect(screen.getByText('等待公司审核')).toBeInTheDocument() })
it('allows active approved company work', () => { setup(); expect(screen.getByText('私有企业内容')).toBeInTheDocument() })
it('preserves explicit legacy access without inventing a tenant', () => { state({ user, company: null, membership: null, legacy_access_available: true }); setup(); expect(screen.getByText('私有企业内容')).toBeInTheDocument() })
it('blocks client sessions even if a stale business result exists', () => { useAuthStore.getState().setSession({ ...user, role: 'client' }, 'test-client'); setup(); expect(screen.getByRole('heading', { name: '请使用客户客户端' })).toBeInTheDocument(); expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument() })
it('does not inherit platform approval rights from company membership', () => { state({ user, company, membership: { ...member, role: 'company_admin' }, legacy_access_available: false }); setup({ mode: 'platform' }); expect(screen.getByText('企业首页')).toBeInTheDocument() })
it('routes global platform admin to the platform workspace', () => { useAuthStore.getState().setSession({ ...user, role: 'admin' }, 'test-admin'); setup(); expect(screen.getByText('平台审核工作台')).toBeInTheDocument() })
it('prevents staff editing while preserving read-only workspace access', () => { state({ user, company, membership: { ...member, role: 'staff', is_bookable: false }, legacy_access_available: false }); setup({ write: true }); expect(screen.getByRole('heading', { name: '当前成员为只读权限' })).toBeInTheDocument() })
it('does not fail open when session verification fails', () => { state(undefined, { isError: true }); setup(); expect(screen.getByRole('alert')).toHaveTextContent('公司权限核验失败'); expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument() })
it('keeps onboarding available without an active membership', () => { state({ user, company: null, membership: null, legacy_access_available: false }); setup({ mode: 'onboarding' }); expect(screen.getByText('私有企业内容')).toBeInTheDocument() })
it('lets a new phone base account enter company onboarding without granting a workspace', () => {
  const baseUser = { ...user, role: 'client' as const }
  useAuthStore.getState().setSession(baseUser, 'test-client')
  state({ user: baseUser, company: null, membership: null, legacy_access_available: false })
  setup({ mode: 'onboarding' })
  expect(screen.getByText('私有企业内容')).toBeInTheDocument()
})
it('preserves a staff member’s explicitly owned historical order without granting company-wide writes', async () => {
  state({ user, company, membership: { ...member, role: 'staff' }, legacy_access_available: true })
  vi.mocked(getOrder).mockResolvedValue({ id: 7, company_id: null, photographer_id: 8, client_id: 2, booking_id: 3, status: 'WAITING_UPLOAD', created_at: '', updated_at: '', archived_at: null })
  setup({ write: true }, '/orders/7/upload')
  expect(await screen.findByText('私有企业内容')).toBeInTheDocument()
  expect(getOrder).toHaveBeenCalledWith(7)
})
it('does not use a legacy flag to grant a staff member writes to a tenant order', async () => {
  state({ user, company, membership: { ...member, role: 'staff' }, legacy_access_available: true })
  vi.mocked(getOrder).mockResolvedValue({ id: 7, company_id: 3, photographer_id: 8, client_id: 2, booking_id: 3, status: 'WAITING_UPLOAD', created_at: '', updated_at: '', archived_at: null })
  setup({ write: true }, '/orders/7/upload')
  expect(await screen.findByRole('heading', { name: '当前成员为只读权限' })).toBeInTheDocument()
  expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument()
})
const ownedOrder = { id: 7, company_id: 3, photographer_id: 8, client_id: 2, booking_id: 3, status: 'WAITING_UPLOAD' as const, created_at: '', updated_at: '', archived_at: null }
it('checks the real order before mounting a photographer’s write page', async () => {
  vi.mocked(getOrder).mockResolvedValue(ownedOrder)
  setup({ write: true }, '/orders/7/upload')
  expect(screen.getByRole('status', { name: '正在核验订单权限' })).toBeInTheDocument()
  expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument()
  expect(await screen.findByText('私有企业内容')).toBeInTheDocument()
  expect(getOrder).toHaveBeenCalledWith(7)
})
it.each([
  ['another photographer', { ...ownedOrder, photographer_id: 9 }],
  ['another company', { ...ownedOrder, company_id: 9 }],
  ['an unknown company', { ...ownedOrder, company_id: undefined }],
  ['a mismatched response', { ...ownedOrder, id: 9 }],
])('denies a write route for %s', async (_label, order) => {
  vi.mocked(getOrder).mockResolvedValue(order)
  setup({ write: true }, '/orders/7/upload')
  expect(await screen.findByRole('heading', { name: '当前成员为只读权限' })).toBeInTheDocument()
  expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument()
})
it('preserves only explicit historical ownership when no company is active', async () => {
  state({ user, company: null, membership: null, legacy_access_available: true })
  vi.mocked(getOrder).mockResolvedValue({ ...ownedOrder, company_id: null })
  setup({ write: true }, '/orders/7/upload')
  expect(await screen.findByText('私有企业内容')).toBeInTheDocument()
})
it.each([
  ['a tenant order', ownedOrder],
  ['another historical owner', { ...ownedOrder, company_id: null, photographer_id: 9 }],
])('does not expand a legacy flag to %s without an active company', async (_label, order) => {
  state({ user, company: null, membership: null, legacy_access_available: true })
  vi.mocked(getOrder).mockResolvedValue(order)
  setup({ write: true }, '/orders/7/upload')
  expect(await screen.findByRole('heading', { name: '当前成员为只读权限' })).toBeInTheDocument()
  expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument()
})
it('does not allow a legacy flag to enter a global write workspace', () => {
  state({ user, company: null, membership: null, legacy_access_available: true })
  setup({ write: true })
  expect(screen.getByRole('heading', { name: '当前成员为只读权限' })).toBeInTheDocument()
  expect(getOrder).not.toHaveBeenCalled()
})
it('keeps a failed object check closed and offers a retry', async () => {
  vi.mocked(getOrder).mockRejectedValue(Error('network'))
  setup({ write: true }, '/orders/7/upload')
  expect(await screen.findByRole('alert')).toHaveTextContent('暂时无法核验此订单的操作权限')
  expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument()
})
it.each([false, true])('requires independent photographer capability for a manager image route: %s', async enabled => {
  state({user,company,membership:{...member,role:'company_admin',is_photographer:enabled},legacy_access_available:false})
  vi.mocked(getOrder).mockResolvedValue(ownedOrder)
  setup({write:true}, '/orders/7/upload')
  if(enabled) expect(await screen.findByText('私有企业内容')).toBeInTheDocument()
  else {
    expect(await screen.findByRole('heading',{name:'当前成员为只读权限'})).toBeInTheDocument()
    expect(screen.queryByText('私有企业内容')).not.toBeInTheDocument()
  }
})
