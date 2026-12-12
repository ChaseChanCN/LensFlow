import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createMemoryRouter, RouterProvider, useParams } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { AxiosError } from 'axios'
import { PhotoEditorPage } from './PhotoEditorPage'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { loadAsset, loadCatalog, loadThumbnail, type PhotoAsset } from '@/api/photoCatalog'
import { useAuthStore } from '@/stores/auth'
import type { DraftState } from '@/components/photo-editor/DraftSession'
vi.mock('@/api/photoCatalog', () => ({ loadAsset: vi.fn(), loadCatalog: vi.fn(), loadThumbnail: vi.fn() }))
vi.mock('@/components/order-photos/useRenditionIndicators', () => ({ useRenditionIndicators: () => ({ data: [] }) }))
vi.mock('@/components/photo-editor/PhotoWorkbench', async () => {
  const { useState } = await import('react')
  const { UnsavedChangesGuard } = await import('@/components/photo-editor/UnsavedChangesGuard')
  const { imageErrorMessage } = await import('@/api/imageEdit')
  function Current({ photo, onPreviewReady, metadataReady, metadataError }: { photo: { id: number }; onPreviewReady?: () => void; metadataReady: boolean; metadataError?: unknown }) {
    const [dirty, setDirty] = useState(false)
    return <>{metadataError ? <p>{imageErrorMessage(metadataError)}</p> : metadataReady ? <><div>真实照片工作台 {photo.id}</div><button onClick={onPreviewReady}>模拟预览就绪</button><button onClick={() => setDirty(true)}>模拟未完成裁剪</button></> : <p>照片专属加载占位</p>}<UnsavedChangesGuard dirty={dirty}/></>
  }
  const draft: DraftState = { status: 'saved', ready: true, dirty: false, parameters: { schema_version: 1, exposure_ev: 0, contrast: 0, saturation: 0 }, revision: 0, source_sha256: '', updated_at: null, historyEpoch: 0 }
  return { PhotoWorkbench: (props: { photo: { id: number }; sidebar?: React.ReactNode | ((draft: DraftState) => React.ReactNode); onPreviewReady?: () => void; metadataReady: boolean; metadataError?: unknown; onReturn?: () => void; returnLabel?: string }) =>
    <div data-testid="stable-editor-shell">{typeof props.sidebar === 'function' ? props.sidebar(draft) : props.sidebar}<button onClick={props.onReturn}>{props.returnLabel}</button><Current key={props.photo.id} {...props}/></div> }
})
vi.mock('@/components/Layout', () => ({ Layout: ({ children }: { children: React.ReactNode }) => <>{children}</> }))
const user = { id: 1, email: 'p@test.com', name: 'P', role: 'photographer' as const, created_at: '' }
const asset = (id: number): PhotoAsset => ({ id, orderId: 1, filename: `real-${id}.jpg`, mimeType: 'image/jpeg', width: 517, height: 606, sizeBytes: 1000, createdAt: '2026-10-17T00:00:00Z', rating: 0, colorLabel: null, pickStatus: 'unmarked', annotationRevision: 0, displayAspectRatio: 517 / 606 })
function Target() { const { id } = useParams(); return <div>返回目标订单 {id}</div> }
function show(path = '/orders/1/photos/2/edit') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const router = createMemoryRouter([
    { path: '/orders/:id/photos/:photoId/edit', element: <ProtectedRoute><PhotoEditorPage /></ProtectedRoute> },
    { path: '/orders/:id', element: <Target/> },
    { path: '/orders/:id/library', element: <div>图库目标</div> },
    { path: '/login', element: <div>请先登录</div> },
  ], { initialEntries: [path] })
  render(<QueryClientProvider client={client}><RouterProvider router={router}/></QueryClientProvider>)
  return { router, user: userEvent.setup(), client }
}
beforeEach(() => {
  vi.clearAllMocks()
  sessionStorage.clear()
  useAuthStore.setState({ user, token: 'test', isAuthenticated: true, verifiedToken: 'test' })
  vi.stubGlobal('URL', class extends URL { static createObjectURL = vi.fn(() => 'blob:test'); static revokeObjectURL = vi.fn() })
  vi.mocked(loadAsset).mockImplementation(async (_order, id) => asset(id))
  vi.mocked(loadCatalog).mockResolvedValue({ items: [asset(2), asset(3)], hasMore: false, nextCursor: null })
  vi.mocked(loadThumbnail).mockResolvedValue(new Blob(['jpeg'], { type: 'image/jpeg' }))
})

it('returns to this order with the original list query from the URL without session memory', async () => {
  const { user, router } = show('/orders/1/photos/2/edit?from=order&returnTo=%2Forders%2F1%3FreturnTo%3D%252Forders%253Fstage%253Dactive%2526q%253D88')
  await screen.findByText('真实照片工作台 2')
  await user.click(screen.getByRole('button', { name: '← 返回订单' }))
  expect(router.state.location.pathname).toBe('/orders/1')
  expect(new URLSearchParams(router.state.location.search).get('returnTo')).toBe('/orders?stage=active&q=88')
})

it('refuses a different order in the editor return URL', async () => {
  const { user, router } = show('/orders/1/photos/2/edit?from=order&returnTo=%2Forders%2F99')
  await screen.findByText('真实照片工作台 2')
  await user.click(screen.getByRole('button', { name: '← 返回订单' }))
  expect(router.state.location.pathname).toBe('/orders/1')
})
it('does not request protected media when unauthenticated', () => {
  useAuthStore.setState({ user: null, token: null, isAuthenticated: false }); show()
  expect(screen.getByText('请先登录')).toBeInTheDocument()
  expect(loadAsset).not.toHaveBeenCalled(); expect(loadCatalog).not.toHaveBeenCalled()
})
it('does not request photos for customer roles', () => {
  useAuthStore.setState({ user: { ...user, role: 'client' } }); show()
  expect(screen.getByText('仅订单摄影师可使用修图工作台')).toBeInTheDocument()
  expect(loadAsset).not.toHaveBeenCalled(); expect(loadCatalog).not.toHaveBeenCalled()
})
it('loads the URL-selected asset and switches through real photo IDs', async () => {
  const { router, user } = show('/orders/1/photos/2/edit?from=order')
  await screen.findByText('真实照片工作台 2')
  expect(screen.getByRole('link', { name: '编辑 real-2.jpg' })).toHaveAttribute('aria-current', 'page')
  await user.click(screen.getByRole('link', { name: '编辑 real-3.jpg' }))
  await screen.findByText('真实照片工作台 3')
  expect(router.state.location.pathname).toBe('/orders/1/photos/3/edit')
  expect(router.state.location.search).toBe('?from=order')
  expect(loadAsset).toHaveBeenLastCalledWith(1, 3, expect.any(AbortSignal))
})
it('reserves the initial renderer for the editing preview before requesting sidebar thumbnails', async () => {
  const { user } = show()
  await screen.findByText('真实照片工作台 2')
  expect(loadThumbnail).not.toHaveBeenCalled()
  expect(screen.getByRole('link', { name: '编辑 real-3.jpg' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '模拟预览就绪' }))
  expect(await screen.findByRole('img', { name: 'real-2.jpg' })).toBeInTheDocument()
  expect(loadThumbnail).toHaveBeenCalledWith(2, 256, expect.any(AbortSignal))
})
it('rejects a selected asset from a different order', async () => {
  vi.mocked(loadAsset).mockResolvedValue({ ...asset(2), orderId: 99 }); show()
  expect(await screen.findByText('该订单中没有这张照片')).toBeInTheDocument()
  expect(screen.queryByText('真实照片工作台 2')).not.toBeInTheDocument()
})
it('rejects a catalog that contains foreign order photos', async () => {
  vi.mocked(loadCatalog).mockResolvedValue({ items: [{ ...asset(3), orderId: 99 }], hasMore: false, nextCursor: null }); show()
  expect(await screen.findByText('图库照片归属无效')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: '编辑 real-3.jpg' })).not.toBeInTheDocument()
})
it('explains permission errors and never mounts the pixel workbench', async () => {
  vi.mocked(loadAsset).mockRejectedValue(Object.assign(new AxiosError('forbidden'), { response: { status: 403 } })); show()
  expect(await screen.findByText('没有权限访问或导出这张照片')).toBeInTheDocument()
  expect(screen.queryByText('真实照片工作台 2')).not.toBeInTheDocument()
})
it('retains library filters and comparison return context', async () => {
  const { user, router } = show('/orders/1/photos/2/edit?from=library&library=rating_min%3D3&compare=2%2C3')
  await screen.findByText('真实照片工作台 2')
  expect(screen.getByRole('button', { name: '← 返回灯箱' })).toBeInTheDocument()
  await user.click(screen.getByRole('link', { name: '编辑 real-3.jpg' }))
  expect(router.state.location.search).toContain('library=rating_min%3D3')
  expect(router.state.location.search).toContain('compare=2%2C3')
})
it('keeps the selected later-page photo visible and supports catalog pagination', async () => {
  vi.mocked(loadCatalog).mockResolvedValueOnce({ items: [asset(3)], hasMore: true, nextCursor: 'next' }).mockResolvedValue({ items: [asset(4)], hasMore: false, nextCursor: null })
  const { user } = show()
  await screen.findByText('真实照片工作台 2')
  expect(screen.getByRole('link', { name: '编辑 real-2.jpg' })).toHaveAttribute('aria-current', 'page')
  await user.click(screen.getByRole('button', { name: '加载更多照片' }))
  expect(await screen.findByRole('link', { name: '编辑 real-4.jpg' })).toBeInTheDocument()
  expect(loadCatalog).toHaveBeenLastCalledWith(1, 'next', expect.any(AbortSignal))
})
it('honors the existing unsaved-change blocker on thumbnail navigation', async () => {
  const { user, router } = show()
  await screen.findByText('真实照片工作台 2')
  await user.click(screen.getByRole('button', { name: '模拟未完成裁剪' }))
  await user.click(screen.getByRole('link', { name: '编辑 real-3.jpg' }))
  expect(await screen.findByRole('dialog', { name: '还有未保存的修改' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/orders/1/photos/2/edit')
  await user.click(screen.getByRole('button', { name: '留在当前页面' }))
  expect(screen.getByText('真实照片工作台 2')).toBeInTheDocument()
  await user.click(screen.getByRole('link', { name: '编辑 real-3.jpg' }))
  await user.click(screen.getByRole('button', { name: '放弃未保存部分并离开' }))
  await screen.findByText('真实照片工作台 3')
})
it('ignores late selected-asset responses after switching routes', async () => {
  let resolve!: (photo: PhotoAsset) => void
  vi.mocked(loadAsset).mockImplementationOnce(() => new Promise(r => { resolve = r })).mockResolvedValue(asset(3))
  const { router } = show()
  await waitFor(() => expect(loadAsset).toHaveBeenCalled())
  await act(async () => { await router.navigate('/orders/1/photos/3/edit') })
  await screen.findByText('真实照片工作台 3')
  await act(async () => { resolve(asset(2)) })
  await waitFor(() => expect(screen.queryByText('真实照片工作台 2')).not.toBeInTheDocument())
})

it('keeps the order shell and sidebar mounted while the next metadata response is pending and on browser back', async () => {
  const { user, router } = show()
  await screen.findByText('真实照片工作台 2')
  const shell = screen.getByTestId('stable-editor-shell')
  const nav = screen.getByRole('navigation', { name: '切换编辑照片' })
  nav.scrollTop = 120
  let resolve!: (value: PhotoAsset) => void
  vi.mocked(loadAsset).mockImplementationOnce(() => new Promise(r => { resolve = r }))
  await user.click(screen.getByRole('link', { name: '编辑 real-3.jpg' }))
  expect(screen.getByTestId('stable-editor-shell')).toBe(shell)
  expect(screen.getByRole('navigation', { name: '切换编辑照片' })).toBe(nav)
  expect(nav.scrollTop).toBe(120)
  expect(screen.getByText('照片专属加载占位')).toBeInTheDocument()
  await act(async () => { resolve(asset(3)) }); await screen.findByText('真实照片工作台 3')
  await act(async () => { await router.navigate(-1) }); await screen.findByText('真实照片工作台 2')
  expect(screen.getByTestId('stable-editor-shell')).toBe(shell)
  expect(nav.scrollTop).toBe(120)
})
