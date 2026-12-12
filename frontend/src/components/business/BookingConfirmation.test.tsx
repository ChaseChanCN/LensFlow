import { beforeEach, expect, it, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { BookingConfirmation } from './BookingConfirmation'
import { useBusinessSession } from './useBusinessSession'
import { confirmBooking, getBooking, type Booking } from '@/api/bookings'
import { listOrders, type Order } from '@/api/orders'
import { listPhotographers, type BusinessSession, type MemberRole } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

vi.mock('./useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/api/bookings', () => ({ confirmBooking: vi.fn(), getBooking: vi.fn() }))
vi.mock('@/api/orders', () => ({ listOrders: vi.fn() }))
vi.mock('@/api/business', async importOriginal => ({ ...await importOriginal<typeof import('@/api/business')>(), listPhotographers: vi.fn() }))
const booking: Booking = { id: 12, client_id: 5, company_id: 3, photographer_id: null, shoot_type: 'portrait', preferred_date: null, contact_info: 'test', note: null, location: null, duration_hours: null, status: 'pending', created_at: '', updated_at: '' }
const confirmed: Booking = { ...booking, status: 'confirmed', photographer_id: 18 }
const order: Order = { id: 87, booking_id: 12, client_id: 5, company_id: 3, photographer_id: 18, status: 'CONFIRMED', created_at: '', updated_at: '', archived_at: null }
const refetchSession = vi.fn()
function businessSession(role: MemberRole = 'company_admin'): BusinessSession {
  return {
    user: { id: 7, name: 'B member', role: 'photographer', email: null, created_at: '' },
    company: { id: 3, name: 'Test Studio', description: null, contact_phone: null, status: 'approved', founder_user_id: 7, reviewed_by: 1, reviewed_at: '', review_reason: null, created_at: '', updated_at: '' },
    membership: { id: 4, company_id: 3, user_id: 7, name: 'B member', role, status: 'active', is_bookable: false, created_at: '', approved_at: '' },
    legacy_access_available: false,
  }
}
function session(data = businessSession()) {
  vi.mocked(useBusinessSession).mockReturnValue({ data, refetch: refetchSession, isError: false, isPending: false, isFetching: false } as unknown as ReturnType<typeof useBusinessSession>)
}
function setup(value = booking, props: { returnTo?: string; onBookingChanged?: (value: Booking) => void } = {}) {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}><MemoryRouter><BookingConfirmation booking={value} {...props} /></MemoryRouter></QueryClientProvider>)
  return userEvent.setup()
}
function apiError(status: number, message: string) {
  return Object.assign(new Error(message), { isAxiosError: true, response: { status, data: { message } } })
}
async function selectAndConfirm(user: ReturnType<typeof userEvent.setup>, id = '18') {
  await screen.findByRole('option', { name: id === '18' ? '本公司摄影师' : '新可预约摄影师' })
  const select = screen.getByLabelText('预约 #12 分配摄影师')
  await vi.waitFor(() => expect(select).toBeEnabled())
  await user.selectOptions(select, id)
  const button = screen.getByRole('button', { name: '确认预约 #12' })
  await vi.waitFor(() => expect(button).toBeEnabled())
  await user.click(button)
}
beforeEach(() => {
  vi.resetAllMocks()
  useAuthStore.getState().setSession({ id: 7, name: 'B member', role: 'photographer', email: null, created_at: '' }, 'test-session')
  session()
  vi.mocked(listPhotographers).mockResolvedValue([{ id: 18, name: '本公司摄影师' }])
  vi.mocked(confirmBooking).mockResolvedValue(confirmed)
  vi.mocked(getBooking).mockResolvedValue(confirmed)
  vi.mocked(listOrders).mockResolvedValue([order])
  refetchSession.mockResolvedValue({ data: businessSession() })
})
it('refreshes the real Booking before reading its unique authorized Order with a different ID', async () => {
  const onBookingChanged = vi.fn()
  const user = setup(booking, { onBookingChanged })
  const option = await screen.findByRole('option', { name: '本公司摄影师' })
  expect(option).toHaveValue('18')
  expect(listPhotographers).toHaveBeenCalledWith(3, expect.any(AbortSignal))
  expect(screen.getByRole('button', { name: '确认预约 #12' })).toBeDisabled()
  await selectAndConfirm(user)
  expect(confirmBooking).toHaveBeenCalledWith(12, 18)
  const link = await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(link).toHaveAttribute('href', '/orders/87?returnTo=%2Forders')
  expect(screen.queryByRole('link', { name: '进入订单 #12 →' })).not.toBeInTheDocument()
  expect(getBooking).toHaveBeenCalledWith(12)
  expect(onBookingChanged).toHaveBeenCalledWith(confirmed)
  expect(vi.mocked(confirmBooking).mock.invocationCallOrder[0]).toBeLessThan(vi.mocked(getBooking).mock.invocationCallOrder[0])
  expect(vi.mocked(getBooking).mock.invocationCallOrder[0]).toBeLessThan(vi.mocked(listOrders).mock.invocationCallOrder[0])
  expect(screen.queryByRole('button', { name: '确认预约 #12' })).not.toBeInTheDocument()
})
it('sends only one confirmation when the action is double clicked while the response is pending', async () => {
  let finish!: (value: Booking) => void
  vi.mocked(confirmBooking).mockReturnValue(new Promise(resolve => { finish = resolve }))
  const user = setup()
  await screen.findByRole('option', { name: '本公司摄影师' })
  await user.selectOptions(screen.getByLabelText('预约 #12 分配摄影师'), '18')
  await user.dblClick(screen.getByRole('button', { name: '确认预约 #12' }))
  expect(confirmBooking).toHaveBeenCalledTimes(1)
  expect(getBooking).not.toHaveBeenCalled()
  await act(async () => { finish(confirmed) })
  await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(confirmBooking).toHaveBeenCalledTimes(1)
})
it('allows a photographer to accept for themselves, without choosing a colleague', async () => {
  session(businessSession('photographer'))
  vi.mocked(listPhotographers).mockResolvedValue([{ id: 7, name: '当前摄影师' }])
  vi.mocked(confirmBooking).mockResolvedValue({ ...confirmed, photographer_id: 7 })
  vi.mocked(getBooking).mockResolvedValue({ ...confirmed, photographer_id: 7 })
  vi.mocked(listOrders).mockResolvedValue([{ ...order, photographer_id: 7 }])
  const user = setup()
  const confirm = await screen.findByRole('button', { name: '确认预约 #12' })
  await vi.waitFor(() => expect(confirm).toBeEnabled())
  expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  await user.click(confirm)
  expect(confirmBooking).toHaveBeenCalledWith(12, 7)
  await screen.findByRole('link', { name: '进入订单 #87 →' })
})
it('keeps staff business data read-only', () => {
  session(businessSession('staff')); setup()
  expect(screen.queryByRole('button', { name: '确认预约 #12' })).not.toBeInTheDocument()
  expect(confirmBooking).not.toHaveBeenCalled()
  expect(listPhotographers).not.toHaveBeenCalled()
})
it.each([
  { name: 'foreign company', value: { ...booking, company_id: 99 }, session: businessSession() },
  { name: 'missing company ownership', value: { ...booking, company_id: undefined }, session: businessSession() },
  { name: 'another photographer assignment', value: { ...booking, photographer_id: 18 }, session: businessSession('photographer') },
  { name: 'another photographer legacy assignment', value: { ...booking, company_id: null, photographer_id: 18 }, session: { ...businessSession(), company: null, membership: null, legacy_access_available: true } },
  { name: 'pending membership', value: booking, session: { ...businessSession(), membership: { ...businessSession().membership!, status: 'pending' as const } } },
])('does not expose confirmation for $name', ({ value, session: data }) => {
  session(data); setup(value)
  expect(screen.queryByRole('button', { name: '确认预约 #12' })).not.toBeInTheDocument()
  expect(confirmBooking).not.toHaveBeenCalled()
  expect(listPhotographers).not.toHaveBeenCalled()
})
it('links an admin with no available members to settings and preserves the original booking return chain', async () => {
  vi.mocked(listPhotographers).mockResolvedValue([])
  setup(booking, { returnTo: '/bookings/12?returnTo=%2Fbookings%3Fstatus%3Dpending' })
  const link = await screen.findByRole('link', { name: '设置成员与预约资格 →' })
  const url = new URL(link.getAttribute('href')!, 'https://lensflow.invalid')
  expect(url.pathname).toBe('/company/members')
  expect(url.searchParams.get('returnTo')).toBe('/bookings/12?returnTo=%2Fbookings%3Fstatus%3Dpending')
  expect(screen.getByRole('button', { name: '确认预约 #12' })).toBeDisabled()
  expect(confirmBooking).not.toHaveBeenCalled()
})
it('does not accept a foreign or unavailable preference absent from the company directory', async () => {
  setup({ ...booking, photographer_id: 999 })
  await screen.findByRole('option', { name: '本公司摄影师' })
  expect(screen.getByRole('button', { name: '确认预约 #12' })).toBeDisabled()
  expect(confirmBooking).not.toHaveBeenCalled()
})
it('keeps confirmation disabled after a directory failure and exposes retry', async () => {
  vi.mocked(listPhotographers).mockRejectedValueOnce(new Error('offline')).mockResolvedValue([{ id: 18, name: '本公司摄影师' }])
  const user = setup()
  expect(await screen.findByRole('alert')).toHaveTextContent('摄影师目录加载失败')
  expect(screen.getByRole('button', { name: '确认预约 #12' })).toBeDisabled()
  await user.click(screen.getByRole('button', { name: '重试' }))
  await screen.findByRole('option', { name: '本公司摄影师' })
  expect(listPhotographers).toHaveBeenCalledTimes(2)
  expect(confirmBooking).not.toHaveBeenCalled()
})
it('recovers a 409 by refreshing authoritative Booking and finding the existing Order without another confirmation', async () => {
  vi.mocked(confirmBooking).mockRejectedValue(apiError(409, '预约状态已改变'))
  const user = setup()
  await selectAndConfirm(user)
  await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(screen.getByRole('alert')).toHaveTextContent('预约状态已改变')
  expect(confirmBooking).toHaveBeenCalledTimes(1)
  expect(getBooking).toHaveBeenCalledWith(12)
})
it('keeps a pending authoritative Booking read-only after 409 and offers only another read', async () => {
  vi.mocked(confirmBooking).mockRejectedValue(apiError(409, '状态冲突'))
  vi.mocked(getBooking).mockResolvedValue(booking)
  const user = setup()
  await selectAndConfirm(user)
  const retry = await screen.findByRole('button', { name: '重新读取订单' })
  expect(screen.queryByText('预约已确认')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '确认预约 #12' })).not.toBeInTheDocument()
  await user.click(retry)
  await vi.waitFor(() => expect(getBooking).toHaveBeenCalledTimes(2))
  expect(confirmBooking).toHaveBeenCalledTimes(1)
  expect(listOrders).not.toHaveBeenCalled()
})
it.each([
  { name: 'missing', orders: [] as Order[], message: '暂未读取到关联订单' },
  { name: 'ambiguous', orders: [order, { ...order, id: 88 }], message: '读取到多个关联订单' },
  { name: 'inconsistent ownership', orders: [{ ...order, company_id: 99 }], message: '关联订单信息与预约不一致' },
])('only rereads a $name order result after confirmation', async ({ orders, message }) => {
  vi.mocked(listOrders).mockResolvedValueOnce(orders).mockResolvedValue([order])
  const user = setup()
  await selectAndConfirm(user)
  expect(await screen.findByText(new RegExp(message))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: /进入订单/ })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '重新读取订单' }))
  await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(confirmBooking).toHaveBeenCalledTimes(1)
  expect(getBooking).toHaveBeenCalledTimes(2)
  expect(listOrders).toHaveBeenCalledTimes(2)
})
it('recovers an uncertain write and failed Order read with GETs only', async () => {
  vi.mocked(confirmBooking).mockRejectedValue(new Error('连接中断'))
  vi.mocked(listOrders).mockRejectedValueOnce(new Error('读取暂不可用')).mockResolvedValue([order])
  const user = setup()
  await selectAndConfirm(user)
  expect(await screen.findByText(/读取确认结果失败/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '确认预约 #12' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '重新读取订单' }))
  await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(confirmBooking).toHaveBeenCalledTimes(1)
})
it('refreshes changed bookability after 422 and requires an explicit new selection before another operation', async () => {
  vi.mocked(confirmBooking).mockRejectedValueOnce(apiError(422, '摄影师不可预约')).mockResolvedValue({ ...confirmed, photographer_id: 19 })
  vi.mocked(getBooking).mockResolvedValueOnce(booking).mockResolvedValue({ ...confirmed, photographer_id: 19 })
  vi.mocked(listPhotographers).mockResolvedValueOnce([{ id: 18, name: '本公司摄影师' }]).mockResolvedValue([{ id: 19, name: '新可预约摄影师' }])
  vi.mocked(listOrders).mockResolvedValue([{ ...order, photographer_id: 19 }])
  const user = setup()
  await selectAndConfirm(user)
  await screen.findByRole('option', { name: '新可预约摄影师' })
  const select = screen.getByLabelText('预约 #12 分配摄影师')
  expect(select).toHaveValue('')
  expect(screen.queryByRole('option', { name: '本公司摄影师' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '确认预约 #12' })).toBeDisabled()
  expect(confirmBooking).toHaveBeenCalledTimes(1)
  await selectAndConfirm(user, '19')
  await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(confirmBooking).toHaveBeenNthCalledWith(2, 12, 19)
})
it('refuses mismatched Booking readback and leaves only read recovery', async () => {
  vi.mocked(getBooking).mockResolvedValueOnce({ ...confirmed, client_id: 999 }).mockResolvedValue(confirmed)
  const user = setup()
  await selectAndConfirm(user)
  expect(await screen.findByText(/预约读取结果与当前地址或归属不一致/)).toBeInTheDocument()
  expect(listOrders).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: '重新读取订单' }))
  await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(confirmBooking).toHaveBeenCalledTimes(1)
})
it('reads an already confirmed Booking without exposing a new confirmation action', async () => {
  setup(confirmed)
  await screen.findByRole('link', { name: '进入订单 #87 →' })
  expect(confirmBooking).not.toHaveBeenCalled()
  expect(listPhotographers).not.toHaveBeenCalled()
  expect(screen.queryByRole('button', { name: '确认预约 #12' })).not.toBeInTheDocument()
})
