import { expect, it, vi } from 'vitest'
import { WorkspaceMetadataQueue } from './useWorkspaceMedia'
const tick = async () => { for (let i = 0; i < 8; i++) await Promise.resolve() }
it('bounds metadata concurrency for visible rows and starts queued requests as slots release', async () => {
  const queue = new WorkspaceMetadataQueue()
  const jobs: { signal: AbortSignal; finish: (value: number) => void }[] = []
  const request = vi.fn((signal: AbortSignal) => new Promise<number>(finish => jobs.push({ signal, finish })))
  const results = Array.from({ length: 5 }, () => queue.run(request, new AbortController().signal))
  expect(request).toHaveBeenCalledTimes(2)
  jobs[0].finish(1); await tick()
  expect(request).toHaveBeenCalledTimes(3)
  jobs[1].finish(2); jobs[2].finish(3); await tick()
  expect(request).toHaveBeenCalledTimes(5)
  jobs[3].finish(4); jobs[4].finish(5)
  expect(await Promise.all(results)).toEqual([1, 2, 3, 4, 5])
  queue.dispose()
})
it('drops cancelled queued work and aborts running work on page/auth disposal', async () => {
  const queue = new WorkspaceMetadataQueue()
  const controllers = Array.from({ length: 3 }, () => new AbortController())
  const signals: AbortSignal[] = []
  const request = vi.fn((signal: AbortSignal) => { signals.push(signal); return new Promise<number>(() => {}) })
  const pending = controllers.map(controller => queue.run(request, controller.signal))
  const settled = Promise.allSettled(pending)
  controllers[2].abort(); queue.dispose()
  expect(signals).toHaveLength(2)
  expect(signals.every(signal => signal.aborted)).toBe(true)
  expect((await settled).every(result => result.status === 'rejected')).toBe(true)
  expect(request).toHaveBeenCalledTimes(2)
})
it('can reactivate after StrictMode cleanup without reviving cancelled work', async () => {
  const queue = new WorkspaceMetadataQueue()
  queue.dispose(); queue.activate()
  expect(await queue.run(async () => 9, new AbortController().signal)).toBe(9)
  queue.dispose()
})
