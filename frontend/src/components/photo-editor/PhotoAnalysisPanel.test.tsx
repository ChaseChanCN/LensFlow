import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AxiosError } from 'axios'
import { beforeEach, expect, it, vi } from 'vitest'
import { getAnalysis, type AnalysisResult } from '@/api/photos'
import { useAuthStore } from '@/stores/auth'
import { PhotoAnalysisPanel } from './PhotoAnalysisPanel'

vi.mock('@/api/photos', () => ({ getAnalysis: vi.fn() }))
const result: AnalysisResult = { id: 10, photo_id: 12, sharpness_score: 151.4, brightness_mean: 120.2,
  highlight_ratio: 0.034, shadow_ratio: 0.02, suggestion: 'need_review', risk_level: 'medium',
  reviewed: false, reviewer_id: null, reviewed_at: null, final_decision: 'pending', created_at: '' }
const failure = (status: number) => Object.assign(new AxiosError('read failed'), { response: { status } })

beforeEach(() => {
  vi.resetAllMocks()
  useAuthStore.setState({ user: { id: 3, email: '', name: 'Photographer', role: 'photographer', created_at: '' }, token: 'test-only', isAuthenticated: true })
  vi.mocked(getAnalysis).mockResolvedValue(result)
})

function show(photoId = 12, metadataReady = true) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const tree = (id: number, ready: boolean, orderId = 7) => <QueryClientProvider client={client}>
    <PhotoAnalysisPanel key={`${orderId}:${id}`} photoId={id} orderId={orderId} metadataReady={ready} />
  </QueryClientProvider>
  const view = render(tree(photoId, metadataReady))
  return { ...view, client, user: userEvent.setup(), change: (id: number, ready = true, orderId = 7) => view.rerender(tree(id, ready, orderId)) }
}

it('displays original-photo analysis in the editing panel using the authenticated shared API', async () => {
  show()
  const panel = screen.getByRole('region', { name: '照片 #12 原图分析' })
  expect(await within(panel).findByText('AI · 需复核')).toBeInTheDocument()
  expect(within(panel).getByText('151.4')).toBeInTheDocument()
  expect(within(panel).getByText('120.2')).toBeInTheDocument()
  expect(within(panel).getByText('3.4%')).toBeInTheDocument()
  expect(within(panel).getByText('2.0%')).toBeInTheDocument()
  expect(within(panel).getByText('中风险')).toBeInTheDocument()
  expect(within(panel).getByText('复核：未复核')).toBeInTheDocument()
  expect(getAnalysis).toHaveBeenCalledWith(12, expect.any(AbortSignal))
  expect(screen.getByText(/基于上传原图，不随修图参数重新分析/)).toBeInTheDocument()
  expect(screen.queryByRole('slider')).not.toBeInTheDocument()
})

it('waits for the existing order-asset membership lookup before requesting analysis', async () => {
  const { change } = show(12, false)
  expect(screen.getByRole('status')).toHaveTextContent('核对当前订单照片后读取分析')
  expect(getAnalysis).not.toHaveBeenCalled()
  change(12)
  expect(await screen.findByText('151.4')).toBeInTheDocument()
})

it('shows a real loading state without inventing a quality score', () => {
  vi.mocked(getAnalysis).mockImplementation(() => new Promise(() => {}))
  show()
  expect(screen.getByRole('status')).toHaveTextContent('正在读取分析结果')
  expect(screen.queryByText(/AI ·/)).not.toBeInTheDocument()
})

it('labels a missing result as awaiting analysis rather than a failed or fabricated analysis', async () => {
  vi.mocked(getAnalysis).mockRejectedValue(failure(404))
  show()
  expect(await screen.findByText('等待分析', { exact: true })).toHaveAttribute('role', 'status')
  expect(screen.queryByText(/AI ·/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '重新读取分析' })).toBeEnabled()
})

it.each([403, 429, 503])('shows HTTP %s failures and retries the actual analysis read', async status => {
  vi.mocked(getAnalysis).mockRejectedValueOnce(failure(status)).mockResolvedValue(result)
  const { user } = show()
  expect(await screen.findByRole('alert')).toHaveTextContent('分析结果读取失败')
  await user.click(screen.getByRole('button', { name: '重新读取分析' }))
  expect(await screen.findByText('151.4')).toBeInTheDocument()
  expect(getAnalysis).toHaveBeenCalledTimes(2)
})

it('keeps absent or invalid metric values absent instead of converting them to zeros', async () => {
  vi.mocked(getAnalysis).mockResolvedValue({ ...result, sharpness_score: null, brightness_mean: Number.NaN,
    highlight_ratio: null, shadow_ratio: Number.POSITIVE_INFINITY })
  show()
  expect(await screen.findByText('分析未返回有效指标，需要复核。')).toBeInTheDocument()
  expect(screen.getAllByText('—')).toHaveLength(4)
  expect(screen.queryByText('0.0%')).not.toBeInTheDocument()
})

it('shows the authoritative saved review result without submitting another review', async () => {
  vi.mocked(getAnalysis).mockResolvedValue({ ...result, reviewed: true, final_decision: 'keep' })
  show()
  expect(await screen.findByText('复核：保留')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '保留' })).not.toBeInTheDocument()
})

it('rejects an analysis response for a different photo', async () => {
  vi.mocked(getAnalysis).mockResolvedValue({ ...result, photo_id: 88 })
  show()
  expect(await screen.findByRole('alert')).toHaveTextContent('分析结果与照片不匹配')
  expect(screen.queryByText('151.4')).not.toBeInTheDocument()
})

it('aborts an obsolete read and never replaces the new photo analysis with its late response', async () => {
  let late!: (value: AnalysisResult) => void
  let previousSignal!: AbortSignal
  vi.mocked(getAnalysis).mockImplementation((id, signal) => id === 12
    ? new Promise(resolve => { previousSignal = signal!; late = resolve })
    : Promise.resolve({ ...result, photo_id: id, sharpness_score: 222.2 }))
  const { change } = show()
  await waitFor(() => expect(getAnalysis).toHaveBeenCalledTimes(1))
  change(13)
  expect(await screen.findByText('222.2')).toBeInTheDocument()
  expect(previousSignal.aborted).toBe(true)
  await act(async () => { late(result) })
  expect(screen.queryByText('151.4')).not.toBeInTheDocument()
  expect(screen.getByRole('region', { name: '照片 #13 原图分析' })).toHaveTextContent('222.2')
})

it('uses separate cache identities when the authenticated user or order context changes', async () => {
  const { change, client } = show()
  await screen.findByText('151.4')
  act(() => { useAuthStore.setState({ user: { id: 4, email: '', name: 'Another', role: 'photographer', created_at: '' } }) })
  await waitFor(() => expect(getAnalysis).toHaveBeenCalledTimes(2))
  change(12, true, 9)
  await waitFor(() => expect(getAnalysis).toHaveBeenCalledTimes(3))
  expect(client.getQueryData(['analysis', 12, 4, 9])).toBeDefined()
})

it('cancels the active analysis request when leaving the editor', async () => {
  let signal!: AbortSignal
  vi.mocked(getAnalysis).mockImplementation((_id, requestSignal) => { signal = requestSignal!; return new Promise(() => {}) })
  const { unmount } = show()
  await waitFor(() => expect(getAnalysis).toHaveBeenCalled())
  unmount()
  expect(signal.aborted).toBe(true)
})
