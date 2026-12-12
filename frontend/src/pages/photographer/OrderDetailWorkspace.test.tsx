import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { OrderDetailPage } from './OrderDetailPage'
import { getOrder, getOrderTimeline, updateOrderStatus, type Order, type OrderTimeline } from '@/api/orders'
import { useAuthStore } from '@/stores/auth'
import { useBusinessSession } from '@/components/business/useBusinessSession'

vi.mock('@/api/orders', () => ({ getOrder: vi.fn(), getOrderTimeline: vi.fn(), updateOrderStatus: vi.fn() }))
vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/components/order-photos/OrderPhotoManager', () => ({ OrderPhotoManager: ({ orderId, navigation, readOnly }: { orderId: number; navigation?: string; readOnly?: boolean }) => <section aria-label="照片管理占位" data-order-id={orderId} data-navigation={navigation} data-read-only={readOnly} /> }))
const order: Order = { id: 7, booking_id: 4, company_id: 3, photographer_id: 1, client_id: 2, status: 'ANALYZING', created_at: '2026-10-27T00:00:00Z', updated_at: '2026-10-28T00:00:00Z', archived_at: null }
beforeEach(() => {
  vi.clearAllMocks()
  useAuthStore.setState({ user: { id: 1, email: 'p@test.com', name: 'P', role: 'photographer', created_at: '' }, token: 'test', isAuthenticated: true })
  vi.mocked(useBusinessSession).mockReturnValue({ data: { user: useAuthStore.getState().user, company: { id: 3, status: 'approved' }, membership: { company_id: 3, user_id: 1, role: 'photographer', status: 'active', is_photographer: true }, legacy_access_available: false } } as unknown as ReturnType<typeof useBusinessSession>)
  vi.mocked(getOrder).mockResolvedValue(order)
  vi.mocked(getOrderTimeline).mockResolvedValue([])
})
function show(path = '/orders/7') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/orders/:id" element={<OrderDetailPage />} />
    <Route path="/orders/:id/analysis" element={<h1>分析工作区</h1>} />
    <Route path="/orders/:id/delivery" element={<h1>交付确认工作区</h1>} />
    <Route path="/orders/:id/retouch" element={<h1>真实修图预览上传</h1>} />
  </Routes></MemoryRouter></QueryClientProvider>)
  return userEvent.setup()
}
it('puts the actual stage and one next action ahead of the existing photo manager', async () => {
  const user = show()
  const stage = await screen.findByRole('region', { name: '当前工作阶段' })
  expect(within(stage).getByRole('heading', { name: '分析中' })).toBeInTheDocument()
  expect(stage.compareDocumentPosition(screen.getByRole('region', { name: '照片管理占位' })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(screen.getByRole('region', { name: '照片管理占位' })).toHaveAttribute('data-navigation', 'workflow')
  await user.click(within(stage).getByRole('button', { name: '查看分析' }))
  expect(screen.getByRole('heading', { name: '分析工作区' })).toBeInTheDocument()
  expect(updateOrderStatus).not.toHaveBeenCalled()
})
it('routes waiting review to actual review instead of pretending a status PATCH publishes a selection set', async () => {
  vi.mocked(getOrder).mockResolvedValue({ ...order, status: 'WAITING_REVIEW' })
  const user = show()
  await user.click(await screen.findByRole('button', { name: '复核照片' }))
  expect(screen.getByRole('heading', { name: '分析工作区' })).toBeInTheDocument()
  expect(updateOrderStatus).not.toHaveBeenCalled()
})
it('keeps workflow navigation order-scoped and formal delivery unavailable before its stage', async () => {
  show()
  const flow = await screen.findByRole('navigation', { name: '订单工作流程' })
  expect(within(flow).getByRole('link', { name: '分析复核' })).toHaveAttribute('href', '/orders/7/analysis?returnTo=%2Forders%2F7')
  expect(within(flow).getByRole('link', { name: '成品库' })).toHaveAttribute('href', '/orders/7/delivery-library?returnTo=%2Forders%2F7')
  expect(within(flow).queryByRole('link', { name: '正式交付' })).not.toBeInTheDocument()
  expect(within(flow).getByText('等待订单进入交付阶段')).toBeInTheDocument()
})
it('retains formal delivery confirmation navigation without marking an order delivered', async () => {
  vi.mocked(getOrder).mockResolvedValue({ ...order, status: 'WAITING_DELIVERY' })
  const user = show()
  await user.click(await screen.findByRole('button', { name: '前往正式交付' }))
  expect(screen.getByRole('heading', { name: '交付确认工作区' })).toBeInTheDocument()
  expect(updateOrderStatus).not.toHaveBeenCalled()
})
it('opens the real retouch upload area instead of advancing the state without a file', async () => {
  vi.mocked(getOrder).mockResolvedValue({ ...order, status: 'RETOUCHING' })
  const user = show()
  await user.click(await screen.findByRole('button', { name: '上传预览' }))
  expect(screen.getByRole('heading', { name: '真实修图预览上传' })).toBeInTheDocument()
  expect(updateOrderStatus).not.toHaveBeenCalled()
})
it('keeps history secondary while preserving readable records and dates', async () => {
  const entry: OrderTimeline = { id: 1, order_id: 7, from_status: 'WAITING_SHOOT', to_status: 'WAITING_UPLOAD', action: 'shoot_done', actor_id: 1, note: '真实拍摄记录', created_at: '2026-10-27T00:00:00Z' }
  vi.mocked(getOrderTimeline).mockResolvedValue([entry])
  const user = show()
  const summary = await screen.findByText('操作记录', { exact: false })
  expect(summary.closest('details')).not.toHaveAttribute('open')
  await user.click(summary)
  expect(screen.getByText('完成拍摄')).toBeVisible()
  expect(screen.getByText('真实拍摄记录')).toBeVisible()
})
it('shows history failures outside the collapsed disclosure and allows retry', async () => {
  vi.mocked(getOrderTimeline).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([])
  const user = show()
  expect(await screen.findByRole('alert')).toHaveTextContent('操作记录加载失败')
  expect(screen.getByRole('heading', { name: '订单 #7' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '重试' }))
  expect(await screen.findByText('暂无记录')).toBeInTheDocument()
})
it('rejects a mismatched order response before rendering private photo management', async () => {
  vi.mocked(getOrder).mockResolvedValue({ ...order, id: 99 })
  show()
  expect(await screen.findByRole('alert')).toHaveTextContent('订单响应与当前地址不匹配')
  expect(screen.queryByRole('region', { name: '照片管理占位' })).not.toBeInTheDocument()
})
it('rejects foreign timeline records without presenting a false empty history', async () => {
  vi.mocked(getOrderTimeline).mockResolvedValue([{ id: 1, order_id: 99, action: 'shoot_done', from_status: 'WAITING_SHOOT', to_status: 'WAITING_UPLOAD', actor_id: 1, note: 'foreign record', created_at: '' }])
  show()
  expect(await screen.findByRole('alert')).toHaveTextContent('操作记录与当前订单不匹配')
  expect(screen.queryByText('foreign record')).not.toBeInTheDocument()
  expect(screen.queryByText('暂无记录')).not.toBeInTheDocument()
})
it('does not fetch data for an invalid order identity', async () => {
  show('/orders/not-a-number')
  expect(screen.getByRole('alert')).toHaveTextContent('订单地址无效')
  expect(getOrder).not.toHaveBeenCalled()
  expect(getOrderTimeline).not.toHaveBeenCalled()
})
it('does not reuse a previous photographer order or timeline after identity changes', async () => {
  show()
  await screen.findByRole('region', { name: '照片管理占位' })
  vi.mocked(getOrder).mockImplementation(() => new Promise(() => {}))
  vi.mocked(getOrderTimeline).mockImplementation(() => new Promise(() => {}))
  act(() => useAuthStore.setState({ user: { id: 8, email: 'other@test.com', name: 'Other', role: 'photographer', created_at: '' } }))
  expect(screen.queryByRole('region', { name: '照片管理占位' })).not.toBeInTheDocument()
  expect(screen.getByRole('status', { name: '正在加载订单' })).toBeInTheDocument()
  expect(getOrder).toHaveBeenCalledTimes(2)
  expect(getOrderTimeline).toHaveBeenCalledTimes(2)
})
it('keeps staff photo management read-only and removes status, upload and editing actions', async () => {
  vi.mocked(useBusinessSession).mockReturnValue({ data: { company: { id: 3, status: 'approved' }, membership: { role: 'staff', status: 'active' }, legacy_access_available: false } } as unknown as ReturnType<typeof useBusinessSession>)
  vi.mocked(getOrder).mockResolvedValue({ ...order, status: 'WAITING_UPLOAD' })
  show()
  expect(await screen.findByRole('region', { name: '照片管理占位' })).toHaveAttribute('data-read-only', 'true')
  expect(screen.queryByRole('button', { name: '上传照片' })).not.toBeInTheDocument()
  expect(screen.queryByRole('navigation', { name: '订单工作流程' })).not.toBeInTheDocument()
  expect(updateOrderStatus).not.toHaveBeenCalled()
})
it('keeps company management actions while image work requires separate capability',async()=>{
  vi.mocked(useBusinessSession).mockReturnValue({data:{user:useAuthStore.getState().user,company:{id:3,status:'approved'},membership:{company_id:3,user_id:1,role:'company_admin',status:'active',is_photographer:false},legacy_access_available:false}} as unknown as ReturnType<typeof useBusinessSession>)
  vi.mocked(getOrder).mockResolvedValue({...order,status:'CONFIRMED'})
  const user=show()
  expect(await screen.findByRole('region',{name:'照片管理占位'})).toHaveAttribute('data-read-only','true')
  expect(screen.queryByRole('navigation',{name:'订单工作流程'})).not.toBeInTheDocument()
  await user.click(screen.getByRole('button',{name:'开始拍摄'}))
  expect(updateOrderStatus).toHaveBeenCalledWith(7,'WAITING_SHOOT','start_shoot')
})
