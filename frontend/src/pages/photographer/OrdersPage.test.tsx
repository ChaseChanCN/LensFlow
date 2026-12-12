import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within, waitFor, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route, useNavigate, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { OrdersPage } from './OrdersPage'
import { listOrders } from '@/api/orders'
import { useAuthStore } from '@/stores/auth'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { loadCatalog, loadThumbnail, type PhotoAsset } from '@/api/photoCatalog'
import type { BusinessSession } from '@/api/business'

vi.mock('@/api/orders', () => ({ listOrders: vi.fn() }))
vi.mock('@/api/auth', () => ({ logout: vi.fn().mockResolvedValue(undefined) }))
vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/api/photoCatalog', () => ({ loadCatalog: vi.fn(), loadThumbnail: vi.fn() }))
const session: BusinessSession = { user: { id: 1, name: '成员', email: null, role: 'photographer', created_at: '' },
  company: { id: 3, name: '光影工作室', description: null, contact_phone: null, status: 'approved', founder_user_id: 1, reviewed_at: null, reviewed_by: null, review_reason: null, created_at: '', updated_at: '' },
  membership: { id: 1, user_id: 1, company_id: 3, name: '成员', role: 'photographer', status: 'active', is_photographer: true, is_bookable: false, created_at: '', approved_at: null }, legacy_access_available: false }
const order = { id: 1, booking_id: 1, company_id: 3, client_id: 2, photographer_id: 1, status: 'CONFIRMED' as const, created_at: '2024-01-01T00:00:00', updated_at: '', archived_at: null }
beforeEach(() => {
  vi.resetAllMocks(); sessionStorage.clear(); useAuthStore.getState().setSession(session.user, 'test-session')
  vi.mocked(useBusinessSession).mockReturnValue({ data: session, isPending: false, isError: false } as unknown as ReturnType<typeof useBusinessSession>)
  vi.mocked(loadCatalog).mockResolvedValue({ items: [], nextCursor: null, hasMore: false })
  vi.stubGlobal('URL', class extends URL { static createObjectURL = vi.fn(() => 'blob:isolated-cover'); static revokeObjectURL = vi.fn() })
  vi.mocked(loadThumbnail).mockResolvedValue(new Blob(['jpeg'], { type: 'image/jpeg' }))
})
function History() {
  const navigate = useNavigate()
  return <><button onClick={() => navigate(-1)}>后退</button><button onClick={() => navigate(1)}>前进</button></>
}
function LibraryTarget() {
  const location = useLocation()
  return <h1>{location.pathname + location.search}</h1>
}
function setup(path = '/orders') {
  const user = userEvent.setup()
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
    <MemoryRouter initialEntries={[path]}><History /><Routes>
      <Route path="/orders" element={<OrdersPage />} />
      <Route path="/orders/:id" element={<h1>订单详情</h1>} />
      <Route path="/orders/:id/library" element={<LibraryTarget />} />
      <Route path="/dashboard" element={<h1>工作台目标</h1>} />
      <Route path="/login" element={<h1>登录目标</h1>} />
    </Routes></MemoryRouter>
  </QueryClientProvider>)
  return user
}
describe('OrdersPage', () => {
  it('renders title and Spinner while loading without an empty state', () => {
    vi.mocked(listOrders).mockReturnValue(new Promise(() => {})); setup()
    expect(screen.getByRole('heading', { name: '订单' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveAccessibleName('正在加载订单')
    expect(screen.queryByRole('heading', { name: '暂无订单' })).not.toBeInTheDocument()
  })
  it('renders the shared empty state', async () => {
    vi.mocked(listOrders).mockResolvedValue([]); setup()
    expect(await screen.findByRole('region', { name: '暂无订单' })).toBeInTheDocument()
    expect(screen.queryByRole('status', { name: '正在加载订单' })).not.toBeInTheDocument()
  })
  it('loads orders and navigates by keyboard with back and forward history', async () => {
    vi.mocked(listOrders).mockResolvedValue([order]); const user = setup()
    const row = await screen.findByRole('article', { name: '订单 #1' })
    expect(within(row).getAllByText('已确认')).toHaveLength(1)
    within(row).getByRole('link', { name: '订单 #1' }).focus(); await user.keyboard('{Enter}')
    expect(screen.getByRole('heading', { name: '订单详情' })).toBeInTheDocument()
    await user.click(screen.getByText('后退'))
    expect(await screen.findByRole('article', { name: '订单 #1' })).toBeInTheDocument()
    await user.click(screen.getByText('前进'))
    expect(screen.getByRole('heading', { name: '订单详情' })).toBeInTheDocument()
  })
  it('shows an actionable load error and retries', async () => {
    vi.mocked(listOrders).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([])
    const user = setup()
    expect(await screen.findByRole('alert')).toHaveTextContent('订单加载失败')
    expect(screen.queryByRole('heading', { name: '暂无订单' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '重试' }))
    expect(await screen.findByRole('heading', { name: '暂无订单' })).toBeInTheDocument()
  })
  it('uses the dashboard route and logs out', async () => {
    vi.mocked(listOrders).mockResolvedValue([]); const user = setup()
    expect(screen.getByRole('link', { name: '工作台' })).toHaveAttribute('href', '/dashboard')
    await user.click(screen.getByRole('button', { name: '打开工作区导航' }))
    expect(screen.getByRole('link', { name: '订单管理' })).toHaveAttribute('aria-current', 'page')
    await user.keyboard('{Escape}')
    await user.click(screen.getByRole('button', { name: '用户菜单' })); await user.click(screen.getByRole('menuitem', { name: '退出' }))
    expect(await screen.findByRole('heading', { name: '登录目标' })).toBeInTheDocument()
    expect(useAuthStore.getState().isAuthenticated).toBe(false)
  })
  it('shows each precise workflow label once without a redundant badge', async () => {
    vi.mocked(listOrders).mockResolvedValue([{ ...order, status: 'CANCELLED' }, { ...order, id: 2, status: 'ARCHIVED' }]); setup()
    expect(await screen.findAllByText('已取消')).toHaveLength(1)
    expect(screen.getByText('已归档')).toBeInTheDocument()
    expect(screen.queryByText('已完成')).not.toBeInTheDocument()
  })
  it('filters actual stages and restores the filter with browser history', async () => {
    vi.mocked(listOrders).mockResolvedValue([order, { ...order, id: 2, status: 'WAITING_DELIVERY' }, { ...order, id: 3, status: 'DELIVERED' }])
    const user = setup('/orders?stage=delivery')
    expect(await screen.findAllByRole('article')).toHaveLength(1)
    expect(screen.getByRole('article')).toHaveAccessibleName('订单 #2')
    expect(screen.getByRole('button', { name: '待交付' })).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByRole('button', { name: '已结束' }))
    expect(screen.getByRole('article')).toHaveAccessibleName('订单 #3')
    await user.click(screen.getByText('后退'))
    expect(screen.getByRole('article')).toHaveAccessibleName('订单 #2')
  })
  it('clears a filtered empty state without pretending that the account has no orders', async () => {
    vi.mocked(listOrders).mockResolvedValue([order])
    const user = setup('/orders?stage=delivery')
    expect(await screen.findByRole('heading', { name: '没有符合筛选的订单' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '暂无订单' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '清除阶段筛选' }))
    expect(screen.getByRole('article')).toHaveAccessibleName('订单 #1')
  })
  it('limits rendered media to twelve rows and progressively reveals more real metadata', async () => {
    vi.mocked(listOrders).mockResolvedValue(Array.from({ length: 25 }, (_, index) => ({ ...order, id: index + 1 })))
    const user = setup()
    expect(await screen.findAllByRole('article')).toHaveLength(12)
    expect(screen.getByText('显示 12 / 25 个订单')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '加载更多订单' }))
    expect(screen.getAllByRole('article')).toHaveLength(24)
    expect(screen.getByText('显示 24 / 25 个订单')).toBeInTheDocument()
    await user.click(within(screen.getByRole('article', { name: '订单 #25' })).getByRole('link', { name: '订单 #25' }))
    expect(screen.getByRole('heading', { name: '订单详情' })).toBeInTheDocument()
    await user.click(screen.getByText('后退'))
    expect(await screen.findAllByRole('article')).toHaveLength(24)
    expect(screen.getByText('显示 24 / 25 个订单')).toBeInTheDocument()
  })
})

it('searches and sorts authorized orders while reusing loaded cover metadata', async () => {
  vi.mocked(listOrders).mockResolvedValue([order, {...order,id:22,booking_id:88}])
  const user=setup('/orders?stage=active')
  await screen.findAllByRole('article')
  await user.type(screen.getByRole('searchbox',{name:'搜索已读取的订单'}),'88')
  expect(screen.getAllByRole('article')).toHaveLength(1)
  expect(screen.getByRole('article')).toHaveAccessibleName('订单 #22')
  expect(screen.getByRole('link',{name:'订单 #22'})).toHaveAttribute('href','/orders/22?returnTo=%2Forders%3Fstage%3Dactive%26q%3D88')
  expect(loadCatalog).toHaveBeenCalledTimes(2)
  expect(listOrders).toHaveBeenCalledTimes(1)
  await user.clear(screen.getByRole('searchbox',{name:'搜索已读取的订单'}))
  await user.click(screen.getByRole('combobox',{name:'订单排序'}))
  await user.click(screen.getByRole('option',{name:'订单编号升序'}))
  expect(screen.getAllByRole('article')[0]).toHaveAccessibleName('订单 #1')
})

const cover = (id = 91, orderId = 1): PhotoAsset => ({ id, orderId, filename: 'sample.jpg', mimeType: 'image/jpeg', width: 800, height: 600, sizeBytes: 2000, createdAt: '2026-11-07T00:00:00Z', displayAspectRatio: 4/3, rating: 0, colorLabel: null, pickStatus: 'unmarked', annotationRevision: 0 })
it('loads authenticated covers and opens the existing editor with recoverable order/list context', async () => {
  vi.mocked(listOrders).mockResolvedValue([{ ...order, status: 'ANALYZING' }])
  vi.mocked(loadCatalog).mockResolvedValue({ items: [cover()], nextCursor: null, hasMore: false })
  const user = setup('/orders?stage=active&q=1')
  expect(await screen.findByRole('img', { name: '订单 #1 照片封面' })).toHaveAttribute('src', 'blob:isolated-cover')
  expect(loadCatalog).toHaveBeenCalledExactlyOnceWith(1, null, expect.any(AbortSignal))
  expect(loadThumbnail).toHaveBeenCalledExactlyOnceWith(91, 256, expect.any(AbortSignal))
  expect(screen.getByRole('link', { name: '进入修图' })).toHaveAttribute('href', expect.stringContaining('/orders/1/photos/91/edit?from=order&returnTo='))
  await user.click(screen.getByRole('button', { name: '订单 #1 更多操作' }))
  const menu = screen.getByRole('menu')
  expect(menu.closest('.pro-order-collection')).toBeNull()
  expect(within(menu).getByRole('menuitem', { name: '进入修图' })).toHaveFocus()
  await user.keyboard('{End}')
  expect(within(menu).getByRole('menuitem', { name: '查看分析结果' })).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '订单 #1 更多操作' })).toHaveFocus()
})
it('opens the existing library without adding unsupported catalog filter parameters', async () => {
  vi.mocked(listOrders).mockResolvedValue([{ ...order, status: 'ANALYZING' }])
  vi.mocked(loadCatalog).mockResolvedValue({ items: [cover()], nextCursor: null, hasMore: false })
  const user = setup('/orders?stage=active&q=1')
  await screen.findByRole('img')
  await user.click(screen.getByRole('button', { name: '订单 #1 更多操作' }))
  await user.click(screen.getByRole('menuitem', { name: '打开照片图库' }))
  expect(screen.getByRole('heading', { name: '/orders/1/library' })).toBeInTheDocument()
})
it('preserves legacy-owner edits without company membership', async () => {
  vi.mocked(listOrders).mockResolvedValue([{ ...order, company_id: null, status: 'ANALYZING' }])
  vi.mocked(useBusinessSession).mockReturnValue({ data: { ...session, company: null, membership: null, legacy_access_available: true }, isPending: false, isError: false } as unknown as ReturnType<typeof useBusinessSession>)
  vi.mocked(loadCatalog).mockResolvedValue({ items: [cover()], nextCursor: null, hasMore: false })
  setup()
  expect(await screen.findByRole('link', { name: '进入修图' })).toHaveAttribute('href', expect.stringContaining('/orders/1/photos/91/edit?from=order&returnTo='))
})
it('offers only read actions to company staff even when a cover is readable', async () => {
  vi.mocked(listOrders).mockResolvedValue([{ ...order, status: 'ANALYZING' }])
  vi.mocked(useBusinessSession).mockReturnValue({ data: { ...session, membership: { ...session.membership!, role: 'staff' } }, isPending: false, isError: false } as unknown as ReturnType<typeof useBusinessSession>)
  vi.mocked(loadCatalog).mockResolvedValue({ items: [cover()], nextCursor: null, hasMore: false })
  const user = setup()
  await screen.findByRole('img')
  expect(screen.getByRole('link', { name: '查看订单' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: '进入修图' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '订单 #1 更多操作' }))
  expect(screen.getAllByRole('menuitem')).toHaveLength(1)
  expect(screen.getByRole('menuitem', { name: '订单详情' })).toBeInTheDocument()
})
it('does not offer image work to a company manager without photographer capability',async()=>{
  vi.mocked(listOrders).mockResolvedValue([{...order,status:'ANALYZING'}])
  vi.mocked(useBusinessSession).mockReturnValue({data:{...session,membership:{...session.membership!,role:'company_admin',is_photographer:false}},isPending:false,isError:false} as unknown as ReturnType<typeof useBusinessSession>)
  vi.mocked(loadCatalog).mockResolvedValue({items:[cover()],nextCursor:null,hasMore:false})
  const user=setup();await screen.findByRole('img')
  expect(screen.queryByRole('link',{name:'进入修图'})).not.toBeInTheDocument()
  await user.click(screen.getByRole('button',{name:'订单 #1 更多操作'}))
  expect(screen.queryByRole('menuitem',{name:'进入修图'})).not.toBeInTheDocument()
  expect(screen.queryByRole('menuitem',{name:'查看分析结果'})).not.toBeInTheDocument()
  expect(screen.getByRole('menuitem',{name:'订单详情'})).toBeInTheDocument()
})
it('rejects a foreign-order catalog and does not request that photo', async () => {
  vi.mocked(listOrders).mockResolvedValue([order])
  vi.mocked(loadCatalog).mockResolvedValue({ items: [cover(99, 300)], nextCursor: null, hasMore: false })
  setup()
  expect(await screen.findByRole('alert')).toHaveTextContent('照片归属无效')
  expect(loadThumbnail).not.toHaveBeenCalled()
  expect(screen.queryByRole('link', { name: '进入修图' })).not.toBeInTheDocument()
})
it('finishes failed catalog state with a retry and distinguishes an empty catalog', async () => {
  vi.mocked(listOrders).mockResolvedValue([order])
  vi.mocked(loadCatalog).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({ items: [], nextCursor: null, hasMore: false })
  const user = setup()
  expect(await screen.findByText('照片请求失败')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '重试订单 #1 照片信息' }))
  expect(await screen.findByText('暂无照片')).toBeInTheDocument()
})
it('finishes a forbidden catalog with an explicit permission state', async () => {
  vi.mocked(listOrders).mockResolvedValue([order])
  vi.mocked(loadCatalog).mockRejectedValue({ isAxiosError: true, response: { status: 403 } })
  setup()
  expect(await screen.findByRole('alert')).toHaveTextContent('无照片访问权限')
  expect(screen.queryByText('正在读取照片')).not.toBeInTheDocument()
  expect(loadThumbnail).not.toHaveBeenCalled()
  expect(screen.queryByRole('link', { name: '进入修图' })).not.toBeInTheDocument()
})
it('retries a failed image decode through the protected thumbnail pool', async () => {
  vi.mocked(listOrders).mockResolvedValue([order])
  vi.mocked(loadCatalog).mockResolvedValue({ items: [cover()], nextCursor: null, hasMore: false })
  const user = setup()
  fireEvent.error(await screen.findByRole('img'))
  expect(screen.getByText('封面加载失败')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '重试订单 #1 封面' }))
  await waitFor(() => expect(loadThumbnail).toHaveBeenCalledTimes(2))
})
