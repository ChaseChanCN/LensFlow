import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { listRenditions, renditionContent, getRendition, type PhotoRendition } from '@/api/photoRenditions'
import { uploadDelivery } from '@/api/deliveries'
import { useAuthStore } from '@/stores/auth'
import { DEFAULT_EDITS } from '@/utils/imageEdit'
import { DeliveryRenditionPicker } from './DeliveryRenditionPicker'

vi.mock('@/api/photoRenditions', () => ({ listRenditions: vi.fn(), renditionContent: vi.fn(), getRendition: vi.fn() }))
vi.mock('@/api/deliveries', () => ({ uploadDelivery: vi.fn() }))
const row: PhotoRendition = { id: 5, order_id: 7, photo_id: 12, version_no: 2, draft_revision: 3,
  parameters: DEFAULT_EDITS, source_sha256: 'a'.repeat(64), sha256: 'b'.repeat(64), state: 'ready',
  size_bytes: 4, width: 600, height: 400, mime: 'image/jpeg', failure_code: null,
  created_at: '2026-10-27T00:00:00Z', updated_at: '2026-10-27T00:00:00Z' }
const delivered = { id: 9, order_id: 7, filename: 'photo-12-v2.jpg', delivered_at: '2026-10-27T00:00:00Z' }
beforeEach(() => {
  vi.resetAllMocks()
  useAuthStore.setState({ user: { id: 1, role: 'photographer', email: '', name: 'P', created_at: '' } })
  vi.mocked(listRenditions).mockResolvedValue([row])
  vi.mocked(getRendition).mockResolvedValue(row)
  vi.mocked(renditionContent).mockResolvedValue(new Blob(['jpeg'], { type: 'image/jpeg' }))
  vi.mocked(uploadDelivery).mockResolvedValue(delivered)
})
function show() {
  const done = vi.fn()
  const view = render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
    <MemoryRouter initialEntries={['/orders/7/delivery?rendition=5']}><DeliveryRenditionPicker orderId={7} onDelivered={done} /></MemoryRouter>
  </QueryClientProvider>)
  return { ...view, done, user: userEvent.setup() }
}
it('requires explicit confirmation and uses existing authenticated JPEG upload; cancel never publishes', async () => {
  let complete!: (value: typeof delivered) => void
  vi.mocked(uploadDelivery).mockReturnValue(new Promise(resolve => { complete = resolve }))
  const { user, done } = show()
  await user.click(await screen.findByRole('button', { name: '使用所选成品' }))
  expect(uploadDelivery).not.toHaveBeenCalled()
  expect(renditionContent).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: '取消' }))
  expect(uploadDelivery).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: '使用所选成品' }))
  await user.click(screen.getByRole('button', { name: '确认交付客户' }))
  await waitFor(() => expect(uploadDelivery).toHaveBeenCalledOnce())
  expect(renditionContent).toHaveBeenCalledWith(7, 5, expect.any(AbortSignal))
  const [orderId, file] = vi.mocked(uploadDelivery).mock.calls[0]
  expect(orderId).toBe(7); expect(file.name).toBe('photo-12-v2.jpg'); expect(file.size).toBe(4)
  expect(screen.getByRole('button', { name: '确认交付客户' })).toBeDisabled()
  expect(done).not.toHaveBeenCalled()
  await act(async () => complete(delivered))
  expect(done).toHaveBeenCalledOnce()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})
it('keeps failures visible and never reports a failed formal upload as delivered', async () => {
  vi.mocked(uploadDelivery).mockRejectedValue(new Error('Order changed'))
  const { user, done } = show()
  await user.click(await screen.findByRole('button', { name: '使用所选成品' }))
  await user.click(screen.getByRole('button', { name: '确认交付客户' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Order changed')
  expect(done).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: '确认交付客户' })).toBeEnabled()
})
it('does not publish a late private content response after leaving the page', async () => {
  let complete!: (value: Blob) => void
  vi.mocked(renditionContent).mockReturnValue(new Promise(resolve => { complete = resolve }))
  const { user, unmount, done } = show()
  await user.click(await screen.findByRole('button', { name: '使用所选成品' }))
  await user.click(screen.getByRole('button', { name: '确认交付客户' }))
  await waitFor(() => expect(renditionContent).toHaveBeenCalledOnce())
  const signal = vi.mocked(renditionContent).mock.calls[0][2]
  unmount(); expect(signal.aborted).toBe(true)
  await act(async () => complete(new Blob(['jpeg'], { type: 'image/jpeg' })))
  expect(uploadDelivery).not.toHaveBeenCalled(); expect(done).not.toHaveBeenCalled()
})
it('cannot choose an unfinished rendition or invent a formal delivery from an empty library', async () => {
  vi.mocked(listRenditions).mockResolvedValue([{ ...row, state: 'generating' }])
  vi.mocked(getRendition).mockResolvedValue({ ...row, state: 'generating' })
  show()
  expect(await screen.findByText('还没有已保存成品')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '使用所选成品' })).not.toBeInTheDocument()
  expect(uploadDelivery).not.toHaveBeenCalled()
})

