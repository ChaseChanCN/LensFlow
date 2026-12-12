import { render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { listRenditions, type PhotoRendition } from '@/api/photoRenditions'
import type { PhotoAsset } from '@/api/photoCatalog'
import { useAuthStore } from '@/stores/auth'
import { DEFAULT_EDITS } from '@/utils/imageEdit'
import type { DraftState } from '@/components/photo-editor/DraftSession'
import { PhotoThumbnailSidebar } from './PhotoThumbnailSidebar'
import type { useOrderPhotoResources } from './useOrderPhotoResources'
import { photoPosition } from './photoPosition'

vi.mock('@/api/photoRenditions', async original => ({ ...await original<typeof import('@/api/photoRenditions')>(), listRenditions: vi.fn() }))
vi.mock('./useOrderPhotoResources', () => ({ usePhotoVisibility: () => ({ visible: false }) }))
const photographer = { id: 1, email: 'p@test.com', name: 'P', role: 'photographer' as const, created_at: '' }
const photo = (id: number): PhotoAsset => ({ id, orderId: 7, filename: `long-original-name-${id}.jpg`, mimeType: 'image/jpeg', width: 1200, height: 800, sizeBytes: 1024, createdAt: '', rating: 0, colorLabel: null, pickStatus: 'unmarked', annotationRevision: 0, displayAspectRatio: 1.5 })
const resources = { assets: [photo(20), photo(40), photo(60)], invalid: false, catalog: { hasNextPage: false, isPending: false, isError: false } } as ReturnType<typeof useOrderPhotoResources>
const row = (id: number, state: PhotoRendition['state']) => ({ id, order_id: 7, photo_id: id, state }) as PhotoRendition
function show({ enabled = true, draft }: { enabled?: boolean; draft?: DraftState } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const view = render(<QueryClientProvider client={client}><MemoryRouter><PhotoThumbnailSidebar resources={resources} selectedId={20} orderId={7}
    path={id => `/orders/7/photos/${id}/edit`} mediaEnabled={enabled} currentDraft={draft} /></MemoryRouter></QueryClientProvider>)
  return { ...view, client }
}
beforeEach(() => {
  vi.clearAllMocks()
  useAuthStore.setState({ user: photographer, token: 'test', isAuthenticated: true })
  vi.mocked(listRenditions).mockResolvedValue([row(20, 'ready'), row(40, 'failed'), row(60, 'queued')])
})
it('uses authenticated order metadata and only labels confirmed ready renditions', async () => {
  show()
  expect(await screen.findByText('已有成品')).toBeInTheDocument()
  expect(listRenditions).toHaveBeenCalledExactlyOnceWith(7, expect.any(AbortSignal))
  expect(screen.getByText('01 / 03')).toBeInTheDocument()
  const selected = screen.getByRole('link', { name: '编辑 long-original-name-20.jpg' })
  expect(selected).toHaveAttribute('aria-current', 'page')
  expect(selected).toHaveAttribute('href', '/orders/7/photos/20/edit')
  expect(screen.queryByText('long-original-name-20.jpg')).not.toBeInTheDocument()
  for (const id of [40, 60]) {
    const item = screen.getByRole('link', { name: `编辑 long-original-name-${id}.jpg` }).closest('.photo-thumbnail-item')!
    expect(within(item as HTMLElement).queryByText('已有成品')).not.toBeInTheDocument()
  }
})
it('shows the current dirty draft instead of implying that an older rendition contains current edits', async () => {
  const draft: DraftState = { status: 'saving', ready: true, dirty: true, parameters: DEFAULT_EDITS, revision: 1, source_sha256: '', updated_at: null, historyEpoch: 0 }
  show({ draft })
  await waitFor(() => expect(listRenditions).toHaveBeenCalledOnce())
  expect(screen.getByText('草稿保存中')).toBeInTheDocument()
  expect(screen.queryByText('已有成品')).not.toBeInTheDocument()
})
it.each(['media not ready', 'customer role', 'no token'] as const)('does not request rendition metadata when %s', async reason => {
  if (reason === 'customer role') useAuthStore.setState({ user: { ...photographer, role: 'client' } })
  if (reason === 'no token') useAuthStore.setState({ token: null })
  show({ enabled: reason !== 'media not ready' })
  expect(listRenditions).not.toHaveBeenCalled()
})
it('never invents a catalog position or total for a deep link outside loaded pages', () => {
  expect(photoPosition([20, 40, 60], 40, false)).toBe('02 / 03')
  expect(photoPosition([20, 40, 60], 40, true)).toBe('02 / 03+')
  expect(photoPosition([20, 40, 60], 200, true)).toBe('#200')
})
