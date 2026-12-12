import { render, screen, within, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, expect, it, vi } from 'vitest'
import { getOrderTimeline, type Order, type OrderTimeline } from '@/api/orders'
import { WorkActivity } from './WorkActivity'
import { activityDate } from '@/utils/workActivity'
import type { DashboardScope } from '@/utils/dashboardTasks'
vi.mock('@/api/orders', () => ({ getOrderTimeline: vi.fn() }))
const scope: DashboardScope = { userId: 7, companyId: 3, role: 'company_admin', key: 'test' }
const order = (id: number, company_id: number | null = 3, photographer_id = 7) => ({ id, company_id, photographer_id, updated_at: '2026-11-07' } as Order)
const event = (order_id: number, actor_id = 7) => ({ id: order_id, order_id, actor_id, action: 'upload', created_at: new Date().toISOString() } as OrderTimeline)
function show(orders: Order[], current = scope) { return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><WorkActivity orders={orders} scope={current} /></QueryClientProvider>) }
beforeEach(() => { vi.resetAllMocks(); vi.mocked(getOrderTimeline).mockImplementation(async id => [event(id)]) })
it('never displays a successful empty graph when every timeline fails, and retries', async () => {
  vi.mocked(getOrderTimeline).mockRejectedValueOnce(new Error('offline'))
  show([order(1)])
  expect(await screen.findByRole('alert')).toHaveTextContent('活动记录读取失败')
  expect(screen.queryByText('个有记录日期')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '重试活动记录' }))
  expect(await screen.findByText('条订单时间线事件')).toBeInTheDocument()
  expect(getOrderTimeline).toHaveBeenCalledTimes(2)
})
it('excludes foreign tenants and legacy records from company view, while mine filters actors', async () => {
  vi.mocked(getOrderTimeline).mockImplementation(async id => [event(id, id === 1 ? 8 : 7)])
  show([order(1), order(2, 3, 8), order(3, null), order(9, 4)])
  await screen.findByText('条订单时间线事件')
  expect(getOrderTimeline).toHaveBeenCalledTimes(2)
  expect(getOrderTimeline).not.toHaveBeenCalledWith(9)
  await userEvent.click(screen.getByRole('button', { name: '本公司订单活动' }))
  await waitFor(() => expect(getOrderTimeline).toHaveBeenCalledTimes(4))
  expect(screen.getByText(text => text.startsWith('已读取 2/2'))).toBeInTheDocument()
  expect(vi.mocked(getOrderTimeline).mock.calls.slice(2).map(call => call[0]).sort()).toEqual([1, 2])
})
it('allows touch selection and direction-key movement through dates', async () => {
  show([order(1)], { ...scope, role: 'photographer' })
  const today = activityDate(new Date())!
  const button = await screen.findByRole('button', { name: today + ' · 1 次已读取订单活动' })
  await userEvent.click(button)
  expect(document.querySelector('.activity-detail')).toHaveTextContent('上传处理 1 次')
  await userEvent.keyboard('{ArrowLeft}')
  expect(document.activeElement).not.toBe(button)
  expect(document.activeElement).toHaveAttribute('data-date')
  expect(within(screen.getByRole('region', { name: '工作轨迹' })).queryByRole('button', { name: '本公司订单活动' })).not.toBeInTheDocument()
})

it('switches 90/365 days locally, resets an excluded date and preserves keyboard reachability', async () => {
  const old = new Date(Date.now() - 120 * 86400000).toISOString()
  vi.mocked(getOrderTimeline).mockResolvedValue([event(1), { ...event(1), id: 12, created_at: old }])
  show([order(1)])
  const total = await screen.findByText('条订单时间线事件')
  expect(total.parentElement).toHaveTextContent('2条订单时间线事件')
  await userEvent.click(screen.getByRole('button', {name: activityDate(old) + ' · 1 次已读取订单活动'}))
  const period = screen.getByRole('group', { name: '活动时段' })
  await userEvent.click(within(period).getByRole('button', { name: '最近90天' }))
  expect(total.parentElement).toHaveTextContent('1条订单时间线事件')
  expect(screen.getByLabelText('最近90天日期网格，可横向滚动')).toBeInTheDocument()
  expect(document.querySelectorAll('.activity-calendar button')).toHaveLength(90)
  expect(document.querySelectorAll('.activity-calendar button[tabindex="0"]')).toHaveLength(1)
  expect(document.querySelector('.activity-detail')).toHaveTextContent('悬停、点击日期')
  await userEvent.click(within(period).getByRole('button', { name: '近一年' }))
  expect(total.parentElement).toHaveTextContent('2条订单时间线事件')
  expect(document.querySelectorAll('.activity-calendar button')).toHaveLength(365)
  expect(getOrderTimeline).toHaveBeenCalledTimes(1)
})
it('distinguishes successful no-event and partial-error views across periods', async () => {
  vi.mocked(getOrderTimeline).mockResolvedValueOnce([]).mockRejectedValueOnce(Error('offline'))
  show([order(1), order(2)])
  expect(await screen.findByRole('alert')).toHaveTextContent('1 个订单记录未读取成功，统计不完整')
  expect(screen.queryByText(/当前时段的已读取订单时间线中暂无事件/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', {name:'最近90天'}))
  expect(screen.getByRole('alert')).toHaveTextContent('统计不完整')
  expect(getOrderTimeline).toHaveBeenCalledTimes(2)
})
it('shows a genuine empty timeline with no manufactured events', async () => {
  vi.mocked(getOrderTimeline).mockResolvedValue([])
  show([order(1)])
  expect(await screen.findByText(/当前时段的已读取订单时间线中暂无事件/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', {name:'最近90天'}))
  expect(screen.getByText('条订单时间线事件').parentElement).toHaveTextContent('0条订单时间线事件')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(document.querySelector('.activity-calendar')).not.toBeInTheDocument()
})
