import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useParams } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, expect, it, vi } from 'vitest'
import { AxiosError } from 'axios'
import { OrderPhotoManager } from './OrderPhotoManager'
import { loadCatalog, loadThumbnail, type PhotoAsset } from '@/api/photoCatalog'
import { getAnalysis, type AnalysisResult } from '@/api/photos'
import { useAuthStore } from '@/stores/auth'
vi.mock('@/api/photoCatalog', () => ({ loadCatalog: vi.fn(), loadThumbnail: vi.fn() }))
vi.mock('@/api/photos', () => ({ getAnalysis: vi.fn(), uploadPhoto: vi.fn() }))
const photo: PhotoAsset = { id: 12, orderId: 7, filename: 'portrait.jpg', mimeType: 'image/jpeg', width: 600, height: 900, sizeBytes: 1000, createdAt: '2026-10-27T00:00:00Z', rating: 0, colorLabel: null, pickStatus: 'unmarked', annotationRevision: 0, displayAspectRatio: 2/3 }
const result: AnalysisResult = { id: 1, photo_id: 12, sharpness_score: 123.4, brightness_mean: 128, highlight_ratio: 0.04, shadow_ratio: null, suggestion: 'need_review', risk_level: 'medium', reviewed: false, reviewer_id: null, reviewed_at: null, final_decision: 'pending', created_at: '' }
const statusError = (status: number) => Object.assign(new AxiosError('failed'), { response: { status } })
function Destination() { const { id, photoId } = useParams(); return <p>编辑订单 {id} 照片 {photoId}</p> }
function show(analyzing = false, navigation: 'default' | 'workflow' = 'default', readOnly = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/orders/7']}><Routes>
    <Route path="/orders/:id" element={<OrderPhotoManager orderId={7} status={analyzing ? 'ANALYZING' : 'WAITING_UPLOAD'} navigation={navigation} readOnly={readOnly} />} />
    <Route path="/orders/:id/photos/:photoId/edit" element={<Destination />} />
  </Routes></MemoryRouter></QueryClientProvider>)
  return { user: userEvent.setup(), client }
}
beforeEach(() => {
  vi.clearAllMocks()
  useAuthStore.setState({ user: { id: 3, email: 'p@test.com', name: 'P', role: 'photographer', created_at: '' }, token: 'test', isAuthenticated: true })
  vi.stubGlobal('URL', class extends URL { static createObjectURL = vi.fn(() => 'blob:test'); static revokeObjectURL = vi.fn() })
  vi.mocked(loadCatalog).mockResolvedValue({ items: [photo], hasMore: false, nextCursor: null })
  vi.mocked(loadThumbnail).mockResolvedValue(new Blob(['jpeg'], { type: 'image/jpeg' }))
  vi.mocked(getAnalysis).mockResolvedValue(result)
})
it('embeds upload, edit entry, gallery and truthful analysis in order', async () => {
  show()
  const image = await screen.findByRole('img', { name: 'portrait.jpg' })
  expect(await screen.findByText('AI · 需复核')).toBeInTheDocument()
  expect(screen.getByText('123.4')).toBeInTheDocument()
  expect(screen.getByText('4.0%')).toBeInTheDocument()
  expect(screen.getByText('—')).toBeInTheDocument()
  const upload = screen.getByRole('button', { name: /点击选择 JPEG 照片/ })
  const edit = screen.getByRole('button', { name: '进入修图' })
  expect(upload.compareDocumentPosition(edit) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(edit.compareDocumentPosition(image) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(loadCatalog).toHaveBeenCalledWith(7, null, expect.any(AbortSignal))
  expect(getAnalysis).toHaveBeenCalledWith(12, expect.any(AbortSignal))
})
it('uses native keyboard-operable links with actual order and photo IDs', async () => {
  const { user } = show()
  const link = await screen.findByRole('link', { name: '编辑 portrait.jpg' })
  expect(link).toHaveAttribute('href', '/orders/7/photos/12/edit?from=order')
  link.focus(); await user.keyboard('{Enter}')
  expect(await screen.findByText('编辑订单 7 照片 12')).toBeInTheDocument()
})
it('opens the first real photo from the edit entry', async () => {
  const { user } = show()
  await waitFor(() => expect(screen.getByRole('button', { name: '进入修图' })).toBeEnabled())
  await user.click(screen.getByRole('button', { name: '进入修图' }))
  expect(await screen.findByText('编辑订单 7 照片 12')).toBeInTheDocument()
})
it('has a useful empty state and disables editing without photos', async () => {
  vi.mocked(loadCatalog).mockResolvedValue({ items: [], hasMore: false, nextCursor: null }); show()
  expect(await screen.findByText('暂无照片')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '进入修图' })).toBeDisabled()
  expect(getAnalysis).not.toHaveBeenCalled(); expect(loadThumbnail).not.toHaveBeenCalled()
})
it('represents missing and processing results without invented scores', async () => {
  vi.mocked(getAnalysis).mockRejectedValue(statusError(404)); show(true)
  expect(await screen.findByText('等待分析结果 · 订单正在分析')).toBeInTheDocument()
  expect(screen.queryByText('AI · 需复核')).not.toBeInTheDocument()
})
it('retries failed analysis reads and keeps incomplete metrics usable', async () => {
  vi.mocked(getAnalysis).mockRejectedValueOnce(statusError(503)).mockResolvedValue({ ...result, sharpness_score: null, brightness_mean: null, highlight_ratio: null })
  const { user } = show()
  expect(await screen.findByRole('alert')).toHaveTextContent('分析结果读取失败')
  await user.click(screen.getByRole('button', { name: '重新读取分析' }))
  expect(await screen.findByText('分析未返回有效指标，需要复核。')).toBeInTheDocument()
  expect(screen.getAllByText('—')).toHaveLength(4)
})
it('does not display analysis belonging to another photo', async () => {
  vi.mocked(getAnalysis).mockResolvedValue({ ...result, photo_id: 99 }); show()
  expect(await screen.findByRole('alert')).toHaveTextContent('分析结果与照片不匹配')
  expect(screen.queryByText('123.4')).not.toBeInTheDocument()
})
it('shows thumbnail failure without nesting a retry button in a link', async () => {
  vi.mocked(loadThumbnail).mockRejectedValueOnce(statusError(403))
  const { user } = show()
  const retry = await screen.findByRole('button', { name: '重试缩略图 portrait.jpg' })
  expect(retry.closest('a')).toBeNull()
  await user.click(retry)
  expect(await screen.findByRole('img', { name: 'portrait.jpg' })).toBeInTheDocument()
})
it('shows catalog permission failures and never requests media', async () => {
  vi.mocked(loadCatalog).mockRejectedValue(statusError(403)); show()
  expect(await screen.findByText('没有权限访问或导出这张照片')).toBeInTheDocument()
  expect(loadThumbnail).not.toHaveBeenCalled(); expect(getAnalysis).not.toHaveBeenCalled()
})
it('releases object URLs when leaving the order gallery', async () => {
  const { user } = show()
  await screen.findByRole('img', { name: 'portrait.jpg' })
  await user.click(screen.getByRole('link', { name: '编辑 portrait.jpg' }))
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test')
})
it('uses the detail workflow navigation without duplicating its library and analysis links', async () => {
  show(false, 'workflow')
  await screen.findByRole('img', { name: 'portrait.jpg' })
  expect(screen.getByRole('button', { name: /点击选择 JPEG 照片/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '进入修图' })).toBeEnabled()
  expect(screen.getByRole('heading', { name: '订单图库 · 1' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: '查看交付库 →' })).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: '筛选与标记 →' })).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: '分析复核 →' })).not.toBeInTheDocument()
})
it('shows real photos and analysis to staff without upload, edit buttons or editing links', async () => {
  show(false, 'workflow', true)
  expect(await screen.findByRole('img', { name: 'portrait.jpg' })).toBeInTheDocument()
  expect(await screen.findByText('AI · 需复核')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '进入修图' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /点击选择 JPEG 照片/ })).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: '编辑 portrait.jpg' })).not.toBeInTheDocument()
})
