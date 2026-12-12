import { describe, it, expect, vi, beforeEach } from 'vitest'
import '@/test-effects-mocks'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { DashboardPage } from './DashboardPage'
import { listBookings, confirmBooking, type Booking } from '@/api/bookings'
import { listOrders, getOrderTimeline, type Order } from '@/api/orders'
import { listMembers, listPhotographers, type BusinessSession, type MemberRole, type Membership } from '@/api/business'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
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
function setup() {
  const user = userEvent.setup()
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const tree = () => <QueryClientProvider client={client}><MemoryRouter initialEntries={['/dashboard']}><Routes>
    <Route path="/dashboard" element={<DashboardPage />} />
    <Route path="/orders" element={<Landing title="订单列表目标" />} />
    <Route path="/orders/:id" element={<Landing title="订单详情目标" />} />
    <Route path="/orders/:id/upload" element={<Landing title="上传目标" />} />
    <Route path="/orders/:id/analysis" element={<Landing title="复核目标" />} />
    <Route path="/bookings" element={<Landing title="预约列表目标" />} />
    <Route path="/bookings/:id" element={<Landing title="预约详情目标" />} />
    <Route path="/company/members" element={<Landing title="成员目标" />} />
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
})

describe('DashboardPage R1 tasks', () => {
  it('shows real administrator blockers and joining requests, with no duplicate settings form', async () => {
    setBusiness(businessSession('company_admin'))
    vi.mocked(listBookings).mockResolvedValue([booking()])
    vi.mocked(listMembers).mockResolvedValue([member(), member({ id: 12, user_id: 8, role: 'staff', status: 'pending' })])
    vi.mocked(listPhotographers).mockResolvedValue([])
    const { user } = setup()
    const notices = await screen.findByRole('region', { name: '公司管理员提醒' })
    expect(await within(notices).findByText(/暂时无人可分配/)).toHaveTextContent('客户仍可提交预约')
    expect(within(notices).getByText(/已加载成员中有 1 位等待加入审核/)).toBeInTheDocument()
    expect(listMembers).toHaveBeenCalledTimes(1)
    expect(listPhotographers).toHaveBeenCalledWith(3, expect.any(AbortSignal))
    const target = within(notices).getByRole('link', { name: '设置成员与预约资格 →' })
    expect(target).toHaveAttribute('href', '/company/members?returnTo=%2Fdashboard')
    expect(within(notices).queryByRole('checkbox')).not.toBeInTheDocument()
    await user.click(target)
    expect(screen.getByRole('heading', { name: '成员目标' })).toBeInTheDocument()
  })

  it('keeps photographer work to assigned orders and authorized bookings without administration APIs', async () => {
    vi.mocked(listBookings).mockResolvedValue([booking(5), booking(6, { photographer_id: 7 }), booking(7, { photographer_id: 8 }), booking(8, { company_id: 4 })])
    vi.mocked(listOrders).mockResolvedValue([order(37), order(38, 'WAITING_REVIEW', { photographer_id: 8 }), order(39, 'WAITING_UPLOAD', { company_id: 4 })])
    setup()
    expect(await screen.findByRole('heading', { name: /订单 #37/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '继续工作' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /预约 #5 · 人像/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /预约 #6 · 人像/ })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /订单 #38|订单 #39|预约 #7|预约 #8/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: '公司管理员提醒' })).not.toBeInTheDocument()
    expect(listMembers).not.toHaveBeenCalled(); expect(listPhotographers).not.toHaveBeenCalled()
  })

  it('gives staff only company dynamics and read-only details even for upload, retouch and delivery stages', async () => {
    setBusiness(businessSession('staff'))
    vi.mocked(listBookings).mockResolvedValue([booking()])
    vi.mocked(listOrders).mockResolvedValue([order(37), order(38, 'RETOUCHING', { photographer_id: 8 }), order(39, 'WAITING_DELIVERY')])
    setup()
    const section = await screen.findByRole('region', { name: '公司订单进度' })
    await within(section).findByRole('heading', { name: /订单 #37/ })
    expect(screen.getByRole('heading', { name: '公司业务进度' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '需你推进的订单' })).not.toBeInTheDocument()
    const links = within(section).getByRole('region', {name:'只读订单动态'}).querySelectorAll('li a')
    expect(links).toHaveLength(3)
    for (const link of links) {
      const target = new URL(link.getAttribute('href')!, 'https://lensflow.invalid')
      expect(target.pathname).toMatch(/^\/orders\/\d+$/)
      expect(target.searchParams.get('returnTo')).toBe('/dashboard')
    }
    expect(screen.getByRole('link', { name: '查看预约 →' })).toHaveAttribute('href', '/bookings/5?returnTo=%2Fdashboard')
    expect(screen.queryByRole('link', { name: /上传照片|修图协作|准备正式交付|核对并确认/ })).not.toBeInTheDocument()
    expect(listMembers).not.toHaveBeenCalled(); expect(listPhotographers).not.toHaveBeenCalled()
  })

  it('separates action from waiting, deduplicates latest states and omits finished orders', async () => {
    vi.mocked(listOrders).mockResolvedValue([
      order(37), order(37, 'WAITING_SELECTION', { updated_at: '2026-11-03T00:00:00Z' }),
      order(38, 'WAITING_DELIVERY', { updated_at: '2026-10-20T00:00:00Z' }), order(39, 'WAITING_REVIEW'),
      order(40, 'WAITING_CLIENT_CONFIRM'), order(41, 'ANALYZING'), order(42, 'DELIVERED'), order(43, 'ARCHIVED'), order(44, 'CANCELLED'),
    ])
    setup()
    const action = await screen.findByRole('region', { name: '需你推进的订单' }), waiting = await screen.findByRole('region', { name: '等待与安排' })
    await within(action).findByRole('heading', { name: /订单 #38/ })
    expect(within(action).getAllByRole('listitem').map(row => within(row).getByRole('heading').textContent)).toEqual([expect.stringContaining('订单 #38'), expect.stringContaining('订单 #39')])
    expect(within(waiting).getAllByRole('listitem')).toHaveLength(3)
    expect(within(waiting).getByText('订单 #37')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /订单 #42|订单 #43|订单 #44/ })).not.toBeInTheDocument()
    for (const row of [...within(action).getAllByRole('listitem'), ...within(waiting).getAllByRole('listitem')]) expect(within(row).getAllByRole('link')).toHaveLength(1)
    expect(within(waiting).getAllByRole('link', { name: '查看进度 →' })).toHaveLength(3)
  })

  it('removes home confirmation forms, renditions and ended-order cards and opens booking details with a return path', async () => {
    vi.mocked(listBookings).mockResolvedValue([booking()]); vi.mocked(listOrders).mockResolvedValue([order(), order(38, 'DELIVERED')])
    const { user } = setup()
    const link = await screen.findByRole('link', { name: '处理预约 →' })
    expect(link).toHaveAttribute('href', '/bookings/5?returnTo=%2Fdashboard')
    expect(screen.queryByRole('button', { name: /确认预约/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '最近成品' })).not.toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(document.querySelector('.workspace-work-grid')).toBeNull()
    expect(confirmBooking).not.toHaveBeenCalled()
    await user.click(link)
    expect(screen.getByRole('heading', { name: '预约详情目标' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('/bookings/5?returnTo=%2Fdashboard')
  })

  it('keeps unfinished requests distinct from empty tasks and first use', async () => {
    let resolveBookings!: (items: Booking[]) => void, resolveOrders!: (items: Order[]) => void
    vi.mocked(listBookings).mockImplementation(() => new Promise(resolve => { resolveBookings = resolve }))
    vi.mocked(listOrders).mockImplementation(() => new Promise(resolve => { resolveOrders = resolve }))
    setup()
    expect(screen.getByRole('status', { name: '正在加载预约' })).toBeInTheDocument()
    expect(screen.getAllByRole('status', { name: '正在加载订单' })).toHaveLength(1)
    expect(screen.queryByText(/暂无待确认预约|暂时没有需要你主动推进|0项|0 项/)).not.toBeInTheDocument()
    await act(async () => { resolveBookings([]); resolveOrders([]) })
    expect(await screen.findByText(/暂无待确认预约/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '当前还没有业务记录' })).toBeInTheDocument()
  })

  it('shows failures without claiming empty or zero tasks', async () => {
    vi.mocked(listBookings).mockRejectedValue(new Error('offline')); vi.mocked(listOrders).mockRejectedValue(new Error('offline'))
    setup()
    expect(await screen.findByRole('heading', { name: '预约加载失败' })).toBeInTheDocument()
    expect(await screen.findAllByRole('heading', { name: '订单任务加载失败' })).toHaveLength(1)
    expect(screen.queryByText(/暂无待确认预约|暂时没有需要你主动推进|当前没有等待|0项|0 项/)).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '当前还没有业务记录' })).not.toBeInTheDocument()
  })

  it('retries orders without hiding valid bookings and preserves the order context in tool links', async () => {
    vi.mocked(listBookings).mockResolvedValue([booking()])
    vi.mocked(listOrders).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([order(37, 'WAITING_REVIEW')])
    const { user } = setup()
    const error = (await screen.findByRole('heading', {name:'订单任务加载失败'})).closest<HTMLElement>('[role=alert]')!
    expect(screen.getByRole('link', { name: '处理预约 →' })).toBeInTheDocument()
    await user.click(within(error).getByRole('button', { name: '重试' }))
    const link = await screen.findByRole('link', { name: '复核照片' })
    const target = new URL(link.getAttribute('href')!, 'https://lensflow.invalid')
    expect(target.pathname).toBe('/orders/37/analysis')
    expect(target.searchParams.get('returnTo')).toBe('/orders/37?returnTo=%2Fdashboard')
  })

  it.each([
    { role: 'company_admin' as const, heading: '先完成接单准备' },
    { role: 'photographer' as const, heading: '当前还没有业务记录' },
    { role: 'staff' as const, heading: '当前还没有业务记录' },
  ])('gives $role an appropriate genuine empty state', async ({ role, heading }) => {
    setBusiness(businessSession(role)); setup()
    expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument()
    if (role === 'company_admin') expect(screen.getByRole('link', { name: '检查成员与预约资格 →' })).toHaveAttribute('href', '/company/members?returnTo=%2Fdashboard')
    else expect(listMembers).not.toHaveBeenCalled()
    expect(screen.queryByText(/0 项|0项|营业额|客户总数/)).not.toBeInTheDocument()
  })

  it('does not call confirmed bookings and finished orders first use', async () => {
    vi.mocked(listBookings).mockResolvedValue([booking(5, { status: 'confirmed' })]); vi.mocked(listOrders).mockResolvedValue([order(37, 'DELIVERED')])
    setup()
    expect(await screen.findByText(/暂无待确认预约/)).toBeInTheDocument()
    expect(screen.getByText('当前没有需要立即处理的订单。')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /当前还没有业务记录|最近结束/ })).not.toBeInTheDocument()
  })

  it('does not confuse failed member or directory reads with zero pending members or unavailable photographers', async () => {
    setBusiness(businessSession('company_admin')); vi.mocked(listBookings).mockResolvedValue([booking()])
    vi.mocked(listMembers).mockRejectedValue(new Error('members unavailable'))
    let rejectDirectory!: (reason: Error) => void
    vi.mocked(listPhotographers).mockImplementation(() => new Promise((_resolve, reject) => { rejectDirectory = reject }))
    setup()
    expect(await screen.findByRole('heading', { name: '成员申请信息读取失败' })).toBeInTheDocument()
    expect(screen.queryByText(/暂时无人可分配|0 位等待加入/)).not.toBeInTheDocument()
    await act(async () => { rejectDirectory(new Error('directory unavailable')) })
    expect(await screen.findByRole('heading', { name: '暂无法核验可分配摄影师' })).toBeInTheDocument()
    expect(screen.queryByText(/暂时无人可分配/)).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: '处理预约 →' })).toBeInTheDocument()
  })

  it('explains the fixed 500-member limit rather than claiming a complete company total', async () => {
    setBusiness(businessSession('company_admin'))
    vi.mocked(listMembers).mockResolvedValue(Array.from({ length: 500 }, (_, index) => member({ id: index + 1, user_id: index + 10, role: 'staff', status: 'pending' })))
    setup()
    expect(await screen.findByText('当前只载入前500位成员，不代表全部成员总数。')).toBeInTheDocument()
    expect(screen.getByText(/已加载成员中有 500 位等待加入审核/)).toBeInTheDocument()
  })

  it('waits for business identity before starting data queries', () => {
    setBusiness(undefined, { isPending: true, isSuccess: false }); setup()
    expect(screen.getByRole('status', { name: '正在核验工作区' })).toBeInTheDocument()
    expect(listBookings).not.toHaveBeenCalled(); expect(listOrders).not.toHaveBeenCalled()
    expect(listMembers).not.toHaveBeenCalled(); expect(listPhotographers).not.toHaveBeenCalled()
  })

  it('withdraws old tasks when identity verification fails and membership is later disabled', async () => {
    vi.mocked(listBookings).mockResolvedValue([booking()]); vi.mocked(listOrders).mockResolvedValue([order()])
    const { rerender } = setup()
    expect(await screen.findByRole('heading', { name: /订单 #37/ })).toBeInTheDocument()
    act(() => { setBusiness(businessSession(), { isError: true, isSuccess: false }); rerender() })
    expect(screen.getByRole('heading', { name: '暂时无法确认当前工作权限' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /订单 #37|预约 #5/ })).not.toBeInTheDocument()
    const disabled = businessSession(); disabled.membership!.status = 'disabled'
    act(() => { setBusiness(disabled); rerender() })
    expect(screen.getByRole('heading', { name: '请先查看公司与成员状态' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /订单 #37|预约 #5/ })).not.toBeInTheDocument()
    expect(listOrders).toHaveBeenCalledTimes(1)
  })

  it('withdraws cached bookings and orders after 403 and rechecks the business session', async () => {
    const refetchSession = setBusiness()
    vi.mocked(listBookings).mockResolvedValue([booking()])
    vi.mocked(listOrders).mockResolvedValueOnce([order()]).mockRejectedValueOnce({ isAxiosError: true, response: { status: 403 } })
    const { client } = setup()
    expect(await screen.findByRole('heading', { name: /订单 #37/ })).toBeInTheDocument()
    await act(async () => { await client.refetchQueries({ queryKey: ['orders'] }) })
    expect(await screen.findByRole('heading', { name: '暂时无法确认当前工作权限' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /订单 #37|预约 #5/ })).not.toBeInTheDocument()
    expect(refetchSession).toHaveBeenCalledTimes(1)
  })

  it('replaces write links with read-only details when the same user becomes staff', async () => {
    vi.mocked(listOrders).mockResolvedValue([order()])
    const { rerender } = setup()
    expect(await screen.findByRole('link', { name: '上传照片' })).toBeInTheDocument()
    act(() => { setBusiness(businessSession('staff')); rerender() })
    expect(screen.queryByRole('link', { name: '上传照片' })).not.toBeInTheDocument()
    expect(await within(await screen.findByRole('region', {name:'只读订单动态'})).findByRole('link', { name: '查看订单' })).toHaveAttribute('href', '/orders/37?returnTo=%2Fdashboard')
    expect(screen.getByRole('heading', { name: '公司业务进度' })).toBeInTheDocument()
  })

  it('limits task rows and sends remaining work to the existing management pages', async () => {
    vi.mocked(listBookings).mockResolvedValue(Array.from({ length: 5 }, (_, index) => booking(index + 1)))
    vi.mocked(listOrders).mockResolvedValue(Array.from({ length: 6 }, (_, index) => order(index + 10)))
    setup()
    const action = await screen.findByRole('region', { name: '需你推进的订单' })
    await waitFor(() => expect(within(action).getAllByRole('listitem')).toHaveLength(4))
    expect(screen.getAllByRole('link', { name: '处理预约 →' })).toHaveLength(3)
    expect(screen.getByText('显示最近收到的3项，其余请进入预约管理。')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '查看进行中订单' })).toHaveAttribute('href', '/orders?stage=active')
    expect(screen.queryByRole('button', { name: /加载更多|更多待确认/ })).not.toBeInTheDocument()
  })
})

it('keeps the company overview separate from owned NULL-company tasks and excludes other owners', async () => {
  setBusiness(businessSession('company_admin'))
  vi.mocked(listOrders).mockResolvedValue([order(37), order(38, 'RETOUCHING', { company_id: null }), order(39, 'RETOUCHING', { company_id: null, photographer_id: 8 }), order(40, 'WAITING_UPLOAD', { company_id: 9 })])
  setup()
  const overview = await screen.findByRole('region', { name: '当前业务概况' })
  await within(overview).findByText('本人历史 · 未关联公司')
  expect(within(overview).getByText('当前公司订单')).toBeInTheDocument()
  expect(within(overview).getByText('可继续推进').nextElementSibling).toHaveTextContent('1')
  expect(within(overview).getByText(/1 个进行中订单，已在任务中单独标注/)).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: /订单 #38.*本人历史/ })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: /订单 #39|订单 #40/ })).not.toBeInTheDocument()
  const resources = screen.getByRole('region', { name: '业务资源' })
  expect(within(resources).getByRole('link', { name: '进行中项目' })).toHaveAttribute('href', '/orders?stage=active')
  expect(within(resources).getByRole('link', { name: '选择订单与照片' })).toHaveAttribute('href', '/orders')
  expect(within(resources).queryByText(/个待确认预约|个进行中订单/)).not.toBeInTheDocument()
})
