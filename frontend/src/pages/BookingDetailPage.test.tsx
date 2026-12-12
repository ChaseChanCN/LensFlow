import type { ReactNode } from 'react'
import { beforeEach, expect, it, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { BookingDetailPage } from './BookingDetailPage'
import { getBooking, updateBooking, type Booking } from '@/api/bookings'
import type { BusinessSession, MemberRole } from '@/api/business'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/api/bookings', () => ({ getBooking: vi.fn(), updateBooking: vi.fn() }))
vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/components/Layout', () => ({ Layout: ({ children }: { children: ReactNode }) => <main>{children}</main> }))
vi.mock('@/components/business/BookingConfirmation', () => ({ BookingConfirmation: () => <div>预约确认区域</div> }))

const booking: Booking = { id: 12, company_id: 3, client_id: 5, photographer_id: null, shoot_type: 'portrait', preferred_date: '2026-11-10', contact_info: 'synthetic-contact', note: 'test note', location: 'test location', duration_hours: 2, status: 'pending', created_at: '', updated_at: '' }
function session(role: MemberRole = 'company_admin'): BusinessSession {
  return {
    user: { id: 7, name: 'B member', role: 'photographer', email: null, created_at: '' },
    company: { id: 3, name: 'Test Studio', description: null, contact_phone: null, status: 'approved', founder_user_id: 7, reviewed_by: 1, reviewed_at: '', review_reason: null, created_at: '', updated_at: '' },
    membership: { id: 4, company_id: 3, user_id: 7, name: 'B member', role, status: 'active', is_bookable: false, created_at: '', approved_at: '' },
    legacy_access_available: false,
  }
}
function mockSession(data: BusinessSession) {
  vi.mocked(useBusinessSession).mockReturnValue({ data, isPending: false, isError: false, isFetching: false, refetch: vi.fn() } as unknown as ReturnType<typeof useBusinessSession>)
}
function LocationResult() {
  const location = useLocation()
  return <p data-testid="destination">{location.pathname + location.search}</p>
}
function setup(path = '/bookings/12?returnTo=%2Fbookings%3Fstatus%3Dpending') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const tree = () => <QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/bookings/:id" element={<BookingDetailPage />} />
    <Route path="/bookings" element={<LocationResult />} />
    <Route path="/dashboard" element={<LocationResult />} />
  </Routes></MemoryRouter></QueryClientProvider>
  const view = render(tree())
  return { client, user: userEvent.setup(), rerender: () => view.rerender(tree()) }
}
beforeEach(() => {
  vi.resetAllMocks()
  const data = session()
  useAuthStore.getState().setSession(data.user, 'synthetic-session')
  mockSession(data)
  vi.mocked(getBooking).mockResolvedValue(booking)
  vi.mocked(updateBooking).mockResolvedValue(booking)
})

it('removes an open edit form when a fresh Booking is already confirmed', async () => {
  const { client, user } = setup()
  await user.click(await screen.findByRole('button', { name: '修改详情' }))
  expect(screen.getByRole('button', { name: '保存修改' })).toBeInTheDocument()
  act(() => client.setQueryData(['booking', '12', 7], { ...booking, status: 'confirmed', photographer_id: 18 }))
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: '保存修改' })).not.toBeInTheDocument())
  expect(screen.queryByRole('button', { name: '修改详情' })).not.toBeInTheDocument()
  expect(updateBooking).not.toHaveBeenCalled()
})

it('withdraws the open write form when current membership changes to staff', async () => {
  const { user, rerender } = setup()
  await user.click(await screen.findByRole('button', { name: '修改详情' }))
  mockSession(session('staff'))
  rerender()
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: '保存修改' })).not.toBeInTheDocument())
  expect(screen.queryByRole('button', { name: '修改详情' })).not.toBeInTheDocument()
  expect(updateBooking).not.toHaveBeenCalled()
})

it('withdraws an open edit form when a photographer loses the Booking assignment', async () => {
  mockSession(session('photographer'))
  vi.mocked(getBooking).mockResolvedValue({ ...booking, photographer_id: 7 })
  const { client, user } = setup()
  await user.click(await screen.findByRole('button', { name: '修改详情' }))
  act(() => client.setQueryData(['booking', '12', 7], { ...booking, photographer_id: 18 }))
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: '保存修改' })).not.toBeInTheDocument())
  expect(updateBooking).not.toHaveBeenCalled()
})

it('does not leave an editable form after authoritative Booking refresh fails', async () => {
  const { client, user } = setup()
  await user.click(await screen.findByRole('button', { name: '修改详情' }))
  vi.mocked(getBooking).mockRejectedValue(new Error('读取失败'))
  await act(async () => { await client.invalidateQueries({ queryKey: ['booking', '12'] }) })
  expect(await screen.findByRole('alert')).toHaveTextContent('预约加载失败')
  expect(screen.queryByRole('button', { name: '保存修改' })).not.toBeInTheDocument()
  expect(updateBooking).not.toHaveBeenCalled()
})

it('returns to the original filtered Booking list after a successful edit', async () => {
  const updated = { ...booking, location: 'new synthetic location' }
  vi.mocked(getBooking).mockResolvedValueOnce(booking).mockResolvedValue(updated)
  vi.mocked(updateBooking).mockResolvedValue(updated)
  const { user } = setup()
  await user.click(await screen.findByRole('button', { name: '修改详情' }))
  await user.clear(screen.getByLabelText('拍摄地点'))
  await user.type(screen.getByLabelText('拍摄地点'), updated.location!)
  await user.click(screen.getByRole('button', { name: '保存修改' }))
  await screen.findByText(updated.location!)
  expect(updateBooking).toHaveBeenCalledWith(12, expect.objectContaining({ location: updated.location }))
  await user.click(screen.getByRole('button', { name: '← 返回预约管理' }))
  expect(screen.getByTestId('destination')).toHaveTextContent('/bookings?status=pending')
})

it.each([
  { name: 'direct deep link', path: '/bookings/12' },
  { name: 'external return target', path: '/bookings/12?returnTo=https%3A%2F%2Fexample.com' },
])('uses the Booking list fallback for a $name', async ({ path }) => {
  const { user } = setup(path)
  await screen.findByRole('button', { name: '修改详情' })
  await user.click(screen.getByRole('button', { name: '← 返回预约管理' }))
  expect(screen.getByTestId('destination')).toHaveTextContent('/bookings')
})

it('preserves an explicit workbench return after viewing the Booking', async () => {
  const { user } = setup('/bookings/12?returnTo=%2Fdashboard')
  await screen.findByRole('button', { name: '修改详情' })
  await user.click(screen.getByRole('button', { name: '← 返回工作台' }))
  expect(screen.getByTestId('destination')).toHaveTextContent('/dashboard')
})
