import { describe, it, expect, vi, beforeEach } from 'vitest'
import '@/test-effects-mocks'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { DashboardR3Preview as DashboardPage } from './DashboardR3Preview'
import { loadCatalog, loadThumbnail } from '@/api/photoCatalog'
import { listRenditions } from '@/api/photoRenditions'
import { listBookings, type Booking } from '@/api/bookings'
import { listOrders, getOrderTimeline, type Order } from '@/api/orders'
import { listMembers, listPhotographers, type BusinessSession, type MemberRole, type Membership } from '@/api/business'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { useAuthStore } from '@/stores/auth'
import { BusinessRoute } from '@/components/business/BusinessRoute'
import type { ReactNode } from 'react'

vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/components/ProtectedRoute', () => ({ ProtectedRoute: ({ children }: { children: ReactNode }) => <>{children}</> }))
vi.mock('@/api/bookings', () => ({ listBookings: vi.fn(), confirmBooking: vi.fn() }))
vi.mock('@/api/business', async original => ({ ...await original<typeof import('@/api/business')>(), listMembers: vi.fn(), listPhotographers: vi.fn() }))
vi.mock('@/api/orders', () => ({ listOrders: vi.fn(), getOrderTimeline: vi.fn() }))

vi.mock('@/api/photoCatalog', () => ({ loadThumbnail: vi.fn().mockResolvedValue(new Blob()), loadCatalog: vi.fn().mockResolvedValue({ items: [], nextCursor: null }) }))
vi.mock('@/api/photoRenditions', () => ({ listRenditions: vi.fn().mockResolvedValue([]) }))

function businessSession(role: MemberRole = 'photographer'): BusinessSession {
  return {
    user: { id: 7, email: null, name: '摄影师', role: 'photographer', created_at: '2026-11-01T00:00:00Z' },
    company: { id: 3, name: '测试工作室', status: 'approved', founder_user_id: 7, description: null, contact_phone: null, reviewed_by: 1, reviewed_at: '', review_reason: null, created_at: '', updated_at: '' },
    membership: { id: 11, company_id: 3, user_id: 7, role, name: '摄影师', status: 'active', is_photographer: role !== 'staff', is_bookable: true, created_at: '', approved_at: '' },
    legacy_access_available: false,
  }
}
function booking(id = 5, overrides: Partial<Booking> = {}): Booking {
  return { id, company_id: 3, client_id: 2, photographer_id: null, shoot_type: '人像', preferred_date: '2026-11-04', contact_info: '', note: null, location: '摄影棚', duration_hours: null, status: 'pending', created_at: '2026-11-01T00:00:00Z', updated_at: '2026-11-01T00:00:00Z', ...overrides }
}
function order(id = 37, status: Order['status'] = 'WAITING_UPLOAD', overrides: Partial<Order> = {}): Order {
  return { id, booking_id: id + 100, company_id: 3, client_id: 2, photographer_id: 7, status, created_at: '2026-11-01T00:00:00Z', updated_at: '2026-11-02T00:00:00Z', archived_at: null, ...overrides }
}
function member(overrides: Partial<Membership> = {}): Membership { return { ...businessSession().membership!, ...overrides } }
function setBusiness(session: BusinessSession | undefined = businessSession(), overrides: Partial<ReturnType<typeof useBusinessSession>> = {}) {
  const refetch = vi.fn().mockResolvedValue({ data: session })
  vi.mocked(useBusinessSession).mockReturnValue({ data: session, isPending: false, isLoading: false, isError: false, isFetching: false, isSuccess: true, dataUpdatedAt: 1, refetch, ...overrides } as ReturnType<typeof useBusinessSession>)
  if (session) useAuthStore.setState({ user: session.user })
  return refetch
}
function Landing({ title }: { title: string }) {
  const location = useLocation()
  return <><h1>{title}</h1><output>{location.pathname}{location.search}</output></>
}
function setup({ formal = false, guarded = false }: { formal?: boolean; guarded?: boolean } = {}) {
  const user = userEvent.setup()
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const page = <DashboardPage preview={!formal} />
  const element = guarded ? <BusinessRoute>{page}</BusinessRoute> : page
  const tree = () => <QueryClientProvider client={client}><MemoryRouter initialEntries={[formal ? '/dashboard' : '/dev/dashboard-r3']}><Routes>
    <Route path="/dev/dashboard-r3" element={element} />
    <Route path="/dashboard" element={element} />
    <Route path="/orders" element={<Landing title="订单列表目标" />} />
    <Route path="/orders/:id" element={<Landing title="订单详情目标" />} />
    <Route path="/orders/:id/upload" element={<Landing title="上传目标" />} />
    <Route path="/orders/:id/analysis" element={<Landing title="复核目标" />} />
    <Route path="/bookings" element={<Landing title="预约列表目标" />} />
    <Route path="/bookings/:id" element={<Landing title="预约详情目标" />} />
    <Route path="/company/members" element={<Landing title="成员目标" />} />
    <Route path="/company/status" element={<Landing title="公司状态目标" />} />
    <Route path="/platform/companies" element={<Landing title="平台审核目标" />} />
  </Routes></MemoryRouter></QueryClientProvider>
  const result = render(tree())
  return { user, client, rerender: () => result.rerender(tree()) }
}
beforeEach(() => {
  vi.resetAllMocks()
  useAuthStore.setState({ user: businessSession().user, token: 'r1-component-session', verifiedToken: 'r1-component-session', isAuthenticated: true })
  setBusiness()
  vi.mocked(listBookings).mockResolvedValue([])
  vi.mocked(listOrders).mockResolvedValue([])
  vi.mocked(getOrderTimeline).mockResolvedValue([])
  vi.mocked(listMembers).mockResolvedValue([member()])
  vi.mocked(listPhotographers).mockResolvedValue([{ id: 7, name: '摄影师' }])
  vi.mocked(listRenditions).mockResolvedValue([])
  vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined)
})


const asset = (orderId: number) => ({ id: orderId + 1000, orderId, filename: 'local.jpg', mimeType: 'image/jpeg', width: 600, height: 800, sizeBytes: 100, createdAt: '2026-11-01T00:00:00Z', displayAspectRatio: .75, rating: 0, colorLabel: null, pickStatus: 'unmarked', annotationRevision: 0 } as Awaited<ReturnType<typeof loadCatalog>>['items'][number])
beforeEach(() => { vi.mocked(loadThumbnail).mockResolvedValue(new Blob()); vi.mocked(loadCatalog).mockReset().mockResolvedValue({ items: [], nextCursor: null, hasMore: false }) })
describe('R3 candidate composition with real authorization', () => {
  it('features a photo-bearing editable order once and preserves nested editor return context', async () => {
    vi.mocked(listOrders).mockResolvedValue([order(37, 'RETOUCHING'), order(38)])
    vi.mocked(loadCatalog).mockImplementation(async id => ({ items: id === 37 ? [asset(37)] : [], nextCursor: null, hasMore: false }))
    setup()
    const featured = await screen.findByRole('region', { name: '继续创作' }, { timeout: 4000 })
    expect(within(featured).getByRole('heading', {name:/订单 #37/})).toBeInTheDocument()
    expect(screen.getAllByRole('heading',{name:/订单 #37/})).toHaveLength(1)
    const link = new URL(within(featured).getByRole('link',{name:'进入修图工作台'}).getAttribute('href')!, 'https://lensflow.invalid')
    expect(link.pathname).toBe('/orders/37/photos/1037/edit')
    expect(new URL(link.searchParams.get('returnTo')!,link.origin).searchParams.get('returnTo')).toBe('/dev/dashboard-r3')
  })
  it('keeps a complete task layout when editable orders have no photos', async () => {
    vi.mocked(listOrders).mockResolvedValue([order(37)])
    vi.mocked(listBookings).mockResolvedValue([booking()])
    setup()
    await screen.findByRole('heading',{name:/订单 #37/})
    await waitFor(() => expect(loadCatalog).toHaveBeenCalled())
    expect(screen.queryByRole('region',{name:'继续创作'})).not.toBeInTheDocument()
    expect(screen.getByRole('link',{name:'上传照片'})).toHaveAttribute('href',expect.stringContaining('/orders/37/upload?'))
  })
  it('does not select a project or show editing and member operations for staff', async () => {
    setBusiness(businessSession('staff'))
    vi.mocked(listOrders).mockResolvedValue([order(37,'RETOUCHING')])
    setup()
    await screen.findByRole('heading',{name:/订单 #37/})
    expect(screen.queryByRole('region',{name:'继续创作'})).not.toBeInTheDocument()
    expect(screen.queryByRole('link',{name:/修图|成员管理|成品库/})).not.toBeInTheDocument()
    expect(listMembers).not.toHaveBeenCalled()
    expect(screen.getByRole('link',{name:'查看订单'})).toHaveAttribute('href','/orders/37?returnTo=%2Fdev%2Fdashboard-r3')
  })
  it('filters other-company and unassigned-to-me orders before any photo reads', async () => {
    vi.mocked(listOrders).mockResolvedValue([order(37),order(38,'RETOUCHING',{photographer_id:8}),order(39,'RETOUCHING',{company_id:4}),order(40,'RETOUCHING',{company_id:null,photographer_id:8})])
    setup()
    await waitFor(() => expect(loadCatalog).toHaveBeenCalledTimes(1))
    expect(loadCatalog).toHaveBeenCalledWith(37,null,expect.any(AbortSignal))
    expect(screen.queryByRole('heading',{name:/订单 #38|订单 #39|订单 #40/})).not.toBeInTheDocument()
  })
  it('keeps historical work explicitly labeled and outside company overview', async () => {
    vi.mocked(listOrders).mockResolvedValue([order(37,'WAITING_UPLOAD',{company_id:null})])
    setup()
    const history = await screen.findByRole('region', { name: '本人历史业务' })
    expect(within(history).getByRole('heading', { name: /订单 #37/ })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: '继续创作' })).not.toBeInTheDocument()
    expect(within(screen.getByRole('region',{name:'当前业务概况'})).getByText('可继续推进').nextElementSibling).toHaveTextContent('0')
  })
  it('shows metadata failure separately and recovers to a real project on retry', async () => {
    vi.mocked(listOrders).mockResolvedValue([order(37,'RETOUCHING')])
    vi.mocked(loadCatalog).mockRejectedValueOnce(new Error('offline')).mockResolvedValue({items:[asset(37)],nextCursor:null,hasMore:false})
    const {user}=setup()
    await user.click(await within(screen.getByRole('region',{name:'待处理事项'})).findAllByRole('button',{name:'重试照片信息'}).then(buttons => buttons[0]))
    expect(await screen.findByRole('region',{name:'继续创作'})).toBeInTheDocument()
  })
  it('does not treat order request failure as an empty successful workspace', async () => {
    vi.mocked(listOrders).mockRejectedValue(new Error('offline'))
    setup()
    await screen.findByText('订单任务加载失败')
    expect(screen.queryByText('暂无公司预约或订单')).not.toBeInTheDocument()
    expect(screen.getByText('订单未加载，暂无法统计活动。')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: '当前业务概况' })).getByText('可继续推进').nextElementSibling).toHaveTextContent('—')
  })
  it('refuses a legacy-only workspace and never reads its dashboard APIs', async () => {
    setBusiness({...businessSession(),company:null,membership:null,legacy_access_available:true})
    setup()
    await screen.findByText('请先查看公司与成员状态')
    expect(listOrders).not.toHaveBeenCalled();expect(loadCatalog).not.toHaveBeenCalled()
  })
  it('puts company-admin business tasks before a company project and keeps newer personal history separate', async () => {
    setBusiness(businessSession('company_admin'))
    vi.mocked(listOrders).mockResolvedValue([
      order(37, 'RETOUCHING'),
      order(38, 'RETOUCHING', { company_id: null, updated_at: '2026-11-07T00:00:00Z' }),
    ])
    vi.mocked(loadCatalog).mockImplementation(async id => ({ items: [asset(id)], nextCursor: null, hasMore: false }))
    setup()
    const featured = await screen.findByRole('region', { name: '继续创作' }, { timeout: 4000 })
    const tasks = screen.getByRole('region', { name: '待处理事项' })
    const history = screen.getByRole('region', { name: '本人历史业务' })
    expect(within(featured).getByRole('heading', { name: /订单 #37/ })).toBeInTheDocument()
    expect(within(featured).queryByRole('heading', { name: /订单 #38/ })).not.toBeInTheDocument()
    expect(within(history).getByRole('heading', { name: /订单 #38/ })).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { name: /订单 #38/ })).toHaveLength(1)
    expect(tasks.compareDocumentPosition(featured) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(within(screen.getByRole('region', { name: '当前业务概况' })).getByText('可继续推进').nextElementSibling).toHaveTextContent('1')
  })
  it('does not promote a historical photo when current-company work has no photos', async () => {
    setBusiness(businessSession('company_admin'))
    vi.mocked(listOrders).mockResolvedValue([
      order(37, 'WAITING_UPLOAD'),
      order(38, 'RETOUCHING', { company_id: null, updated_at: '2026-11-07T00:00:00Z' }),
    ])
    vi.mocked(loadCatalog).mockImplementation(async id => ({ items: id === 38 ? [asset(id)] : [], nextCursor: null, hasMore: false }))
    setup()
    const companyTasks = await screen.findByRole('region', { name: '待处理事项' })
    await within(companyTasks).findByRole('heading', { name: /订单 #37/ })
    const history = screen.getByRole('region', { name: '本人历史业务' })
    const historyLink = await within(history).findByRole('link', { name: '进入修图' })
    expect(screen.queryByRole('region', { name: '继续创作' })).not.toBeInTheDocument()
    expect(within(companyTasks).getByRole('link', { name: '上传照片' })).toBeInTheDocument()
    expect(within(companyTasks).queryByRole('heading', { name: /订单 #38/ })).not.toBeInTheDocument()
    const target = new URL(historyLink.getAttribute('href')!, 'https://lensflow.invalid')
    expect(target.pathname).toBe('/orders/38/photos/1038/edit')
    expect(new URL(target.searchParams.get('returnTo')!, target.origin).searchParams.get('returnTo')).toBe('/dev/dashboard-r3')
    expect(companyTasks.parentElement).not.toHaveClass('has-project')
  })
  it('puts a photographer own current-company project first without promoting another assignee or completed work', async () => {
    vi.mocked(listOrders).mockResolvedValue([
      order(37, 'RETOUCHING'),
      order(38, 'RETOUCHING', { photographer_id: 8, updated_at: '2026-11-07T00:00:00Z' }),
      order(39, 'RETOUCHING', { company_id: null, updated_at: '2026-11-07T00:00:00Z' }),
      order(40, 'DELIVERED', { updated_at: '2026-11-07T00:00:00Z' }),
    ])
    vi.mocked(loadCatalog).mockImplementation(async id => ({ items: [asset(id)], nextCursor: null, hasMore: false }))
    setup()
    const featured = await screen.findByRole('region', { name: '继续创作' }, { timeout: 4000 })
    const tasks = screen.getByRole('region', { name: '待处理事项' })
    expect(within(featured).getByRole('heading', { name: /订单 #37/ })).toBeInTheDocument()
    expect(featured.compareDocumentPosition(tasks) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(within(screen.getByRole('region', { name: '本人历史业务' })).getByRole('heading', { name: /订单 #39/ })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /订单 #38|订单 #40/ })).not.toBeInTheDocument()
    expect(vi.mocked(loadCatalog).mock.calls.map(([id]) => id)).not.toEqual(expect.arrayContaining([38]))
    expect(vi.mocked(loadCatalog).mock.calls.map(([id]) => id)).not.toEqual(expect.arrayContaining([40]))
  })
  it('keeps staff personal history read-only as well as company business dynamics', async () => {
    setBusiness(businessSession('staff'))
    vi.mocked(listOrders).mockResolvedValue([
      order(37, 'RETOUCHING'),
      order(38, 'RETOUCHING', { company_id: null }),
    ])
    vi.mocked(loadCatalog).mockImplementation(async id => ({ items: [asset(id)], nextCursor: null, hasMore: false }))
    setup()
    const history = await screen.findByRole('region', { name: '本人历史业务' })
    const company = screen.getByRole('region', { name: '公司订单进度' })
    expect(within(history).getByRole('link', { name: '查看订单' })).toHaveAttribute('href', '/orders/38?returnTo=%2Fdev%2Fdashboard-r3')
    expect(within(company).getByRole('link', { name: '查看订单' })).toHaveAttribute('href', '/orders/37?returnTo=%2Fdev%2Fdashboard-r3')
    expect(screen.queryByRole('region', { name: '继续创作' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /修图|成员管理|准备正式交付/ })).not.toBeInTheDocument()
    expect(listMembers).not.toHaveBeenCalled()
    expect(listPhotographers).not.toHaveBeenCalled()
  })
})

it('does not feature creative work for a company administrator without photographer capability', async () => {
  const session=businessSession('company_admin'); session.membership!.is_photographer=false
  setBusiness(session); vi.mocked(listOrders).mockResolvedValue([order(37,'RETOUCHING')])
  vi.mocked(loadCatalog).mockResolvedValue({items:[asset(37)],nextCursor:null,hasMore:false})
  setup(); await screen.findByRole('heading',{name:/订单 #37/})
  expect(screen.queryByRole('region',{name:'继续创作'})).not.toBeInTheDocument()
  expect(screen.queryByRole('link',{name:'进入修图'})).not.toBeInTheDocument()
  expect(screen.getByRole('link',{name:'成员管理'})).toBeInTheDocument()
})

describe('R3.1 formal dashboard integration', () => {
  it('keeps formal resources, booking and nested editor returns on /dashboard without preview chrome', async () => {
    setBusiness(businessSession('company_admin'))
    vi.mocked(listBookings).mockResolvedValue([booking()])
    vi.mocked(listOrders).mockResolvedValue([order(37, 'RETOUCHING')])
    vi.mocked(loadCatalog).mockResolvedValue({ items: [asset(37)], nextCursor: null, hasMore: false })
    setup({ formal: true, guarded: true })
    const featured = await screen.findByRole('region', { name: '继续创作' }, { timeout: 4000 })
    expect(screen.queryByText('本地构图预览 · R3.1')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /对照 R2/ })).not.toBeInTheDocument()
    for (const name of ['预约管理', '订单管理', '成品库', '成员管理']) {
      const resource = new URL(screen.getByRole('link', { name }).getAttribute('href')!, 'https://lensflow.invalid')
      expect(resource.searchParams.get('returnTo')).toBe('/dashboard')
    }
    const bookingTarget = new URL(screen.getByRole('link', { name: '处理预约' }).getAttribute('href')!, 'https://lensflow.invalid')
    expect(bookingTarget.searchParams.get('returnTo')).toBe('/dashboard')
    const editor = new URL(within(featured).getByRole('link', { name: '进入修图工作台' }).getAttribute('href')!, 'https://lensflow.invalid')
    expect(new URL(editor.searchParams.get('returnTo')!, editor.origin).searchParams.get('returnTo')).toBe('/dashboard')
  })
  it('keeps a formal photographer focused on their project and without administrative resources', async () => {
    vi.mocked(listOrders).mockResolvedValue([order(37, 'RETOUCHING')])
    vi.mocked(loadCatalog).mockResolvedValue({ items: [asset(37)], nextCursor: null, hasMore: false })
    setup({ formal: true, guarded: true })
    const featured = await screen.findByRole('region', { name: '继续创作' }, { timeout: 4000 })
    expect(within(featured).getByRole('heading', { name: /订单 #37/ })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: '成员管理' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: '工作室状态' })).toHaveAttribute('href', '/company/status?returnTo=%2Fdashboard')
    expect(listMembers).not.toHaveBeenCalled()
  })
  it('routes the formal platform administrator to the independent platform workspace before business reads', async () => {
    const session = businessSession()
    session.user.role = 'admin'
    session.company = null
    session.membership = null
    setBusiness(session)
    setup({ formal: true, guarded: true })
    expect(await screen.findByRole('heading', { name: '平台审核目标' })).toBeInTheDocument()
    expect(listOrders).not.toHaveBeenCalled()
    expect(loadCatalog).not.toHaveBeenCalled()
  })
  it.each(['pending', 'disabled'] as const)('keeps a formal %s membership on its status flow without mounting business reads', async status => {
    const session = businessSession()
    session.membership!.status = status
    setBusiness(session)
    setup({ formal: true, guarded: true })
    expect(await screen.findByRole('heading', { name: '公司状态目标' })).toBeInTheDocument()
    expect(listOrders).not.toHaveBeenCalled()
    expect(loadCatalog).not.toHaveBeenCalled()
  })
})
