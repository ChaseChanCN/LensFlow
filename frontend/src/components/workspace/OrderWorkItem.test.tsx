import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { loadCatalog, loadThumbnail, type PhotoAsset } from '@/api/photoCatalog'
import type { Order } from '@/api/orders'
import { useAuthStore } from '@/stores/auth'
import { OrderWorkItem } from './OrderWorkItem'
import { useWorkspaceMedia } from './useWorkspaceMedia'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import type { BusinessSession } from '@/api/business'

vi.mock('@/api/photoCatalog', () => ({ loadCatalog: vi.fn(), loadThumbnail: vi.fn() }))
vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
const order: Order = { id: 37, booking_id: 2, client_id: 4, company_id: 3, photographer_id: 7, status: 'ANALYZING', created_at: '2026-10-01T00:00:00Z', updated_at: '2026-10-30T00:00:00Z', archived_at: null }
const session: BusinessSession = { user: { id: 7, name: 'P', email: null, role: 'photographer', created_at: '' },
  company: { id: 3, name: '公司', description: null, contact_phone: null, status: 'approved', founder_user_id: 7, reviewed_at: null, reviewed_by: null, review_reason: null, created_at: '', updated_at: '' },
  membership: { id: 4, user_id: 7, company_id: 3, name: 'P', role: 'photographer', status: 'active', is_photographer: true, is_bookable: false, created_at: '', approved_at: null }, legacy_access_available: true }
const photo = (id: number): PhotoAsset => ({ id, orderId: 37, filename: `photo-${id}.jpg`, mimeType: 'image/jpeg', width: 1920, height: 1280, sizeBytes: 1000, createdAt: '2026-10-01T00:00:00Z', displayAspectRatio: 1.5, rating: 0, colorLabel: null, pickStatus: 'unmarked', annotationRevision: 0 })
function Harness() { const media = useWorkspaceMedia(); return <OrderWorkItem order={order} media={media} /> }
function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  return render(<QueryClientProvider client={client}><MemoryRouter><Harness /></MemoryRouter></QueryClientProvider>)
}
const createUrl = vi.fn(() => 'blob:private-cover'), revokeUrl = vi.fn()
beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(useBusinessSession).mockReturnValue({ data: session, isPending: false, isError: false } as unknown as ReturnType<typeof useBusinessSession>)
  useAuthStore.setState({ user: { id: 7, name: 'P', email: 'p@test.com', role: 'photographer', created_at: '' }, token: 'test', isAuthenticated: true })
  vi.stubGlobal('URL', class extends URL { static createObjectURL = createUrl; static revokeObjectURL = revokeUrl })
  vi.mocked(loadCatalog).mockResolvedValue({ items: [photo(5)], nextCursor: null, hasMore: false })
  vi.mocked(loadThumbnail).mockResolvedValue(new Blob(['jpeg'], { type: 'image/jpeg' }))
})
afterEach(() => vi.unstubAllGlobals())
it('loads a real authenticated cover for the correct order and releases its object URL', async () => {
  const view = show()
  expect(await screen.findByRole('img', { name: '订单 #37 照片封面' })).toHaveAttribute('src', 'blob:private-cover')
  expect(loadCatalog).toHaveBeenCalledExactlyOnceWith(37, null, expect.any(AbortSignal))
  expect(loadThumbnail).toHaveBeenCalledExactlyOnceWith(5, 512, expect.any(AbortSignal))
  expect(screen.getByText('1 张照片')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: '查看分析' })).toHaveAttribute('href', '/orders/37/analysis?returnTo=%2Forders%2F37%3FreturnTo%3D%252Fdashboard')
  view.unmount()
  expect(revokeUrl).toHaveBeenCalledExactlyOnceWith('blob:private-cover')
})
it('does not mislabel the loaded catalog page as the full total', async () => {
  vi.mocked(loadCatalog).mockResolvedValue({ items: Array.from({ length: 50 }, (_, index) => photo(index + 1)), nextCursor: 'next', hasMore: true })
  show()
  expect(await screen.findByText('50+ 张照片')).toBeInTheDocument()
  expect(loadThumbnail).toHaveBeenCalledTimes(1)
})
it('keeps navigation available when the cover fails and retries the authenticated media request', async () => {
  vi.mocked(loadThumbnail).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(new Blob(['jpeg'], { type: 'image/jpeg' }))
  show()
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: '重试订单 #37 封面' }))
  expect(await screen.findByRole('img', { name: '订单 #37 照片封面' })).toBeInTheDocument()
  expect(loadThumbnail).toHaveBeenCalledTimes(2)
  expect(screen.getByRole('link', { name: '查看分析' })).toBeEnabled()
})
it('does not request private media for a missing token', () => {
  useAuthStore.setState({ token: null })
  show()
  expect(loadCatalog).not.toHaveBeenCalled()
  expect(loadThumbnail).not.toHaveBeenCalled()
  expect(screen.getByText('照片信息未读取')).toBeInTheDocument()
})
it('refuses a foreign-order cached catalog before requesting a thumbnail', async () => {
  vi.mocked(loadCatalog).mockResolvedValue({ items: [{ ...photo(5), orderId: 90 }], nextCursor: null, hasMore: false })
  show()
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('照片归属无效'))
  expect(loadThumbnail).not.toHaveBeenCalled()
  expect(screen.queryByRole('img')).not.toBeInTheDocument()
})
it('offers a readable order detail instead of a write tool to staff', () => {
  vi.mocked(useBusinessSession).mockReturnValue({ data: { ...session, membership: { ...session.membership!, role: 'staff' } }, isPending: false, isError: false } as unknown as ReturnType<typeof useBusinessSession>)
  show()
  expect(screen.getByRole('link', { name: '查看订单' })).toHaveAttribute('href', '/orders/37?returnTo=%2Fdashboard')
  expect(screen.queryByRole('link', { name: '查看分析' })).not.toBeInTheDocument()
})
it('does not expose another photographer’s write action despite a legacy flag', () => {
  vi.mocked(useBusinessSession).mockReturnValue({ data: { ...session, user: { ...session.user, id: 9 }, membership: { ...session.membership!, user_id: 9 } }, isPending: false, isError: false } as unknown as ReturnType<typeof useBusinessSession>)
  show()
  expect(screen.getByRole('link', { name: '查看订单' })).toHaveAttribute('href', '/orders/37?returnTo=%2Fdashboard')
  expect(screen.queryByRole('link', { name: '查看分析' })).not.toBeInTheDocument()
})
