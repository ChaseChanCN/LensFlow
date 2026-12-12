import { useEffect, useMemo } from 'react'
import { ThumbnailPool } from '@/components/photo-library/ThumbnailPool'
import { useAuthStore } from '@/stores/auth'

type Pending = { controller: AbortController; start: () => Promise<void>; cancel: () => void }
const aborted = () => new DOMException('Request aborted', 'AbortError')

/** One page owns two metadata requests and two thumbnail requests at a time. */
export class WorkspaceMetadataQueue {
  private pending: Pending[] = []
  private all = new Set<Pending>()
  private active = 0
  private stopped = false
  run = <T,>(request: (signal: AbortSignal) => Promise<T>, signal: AbortSignal): Promise<T> => new Promise((resolve, reject) => {
    if (signal.aborted || this.stopped) { reject(aborted()); return }
    const controller = new AbortController()
    const cleanup = () => { signal.removeEventListener('abort', cancel); this.all.delete(task) }
    const cancel = () => {
      controller.abort()
      const index = this.pending.indexOf(task)
      if (index >= 0) { this.pending.splice(index, 1); cleanup() }
      reject(aborted())
    }
    const task: Pending = { controller, cancel, start: async () => {
      try { const result = await request(controller.signal); if (!controller.signal.aborted) resolve(result) }
      catch (error) { reject(error) }
      finally { cleanup() }
    } }
    signal.addEventListener('abort', cancel, { once: true })
    this.all.add(task); this.pending.push(task); this.pump()
  })
  private pump() {
    while (!this.stopped && this.active < 2 && this.pending.length) {
      const task = this.pending.shift()!
      this.active++
      void task.start().finally(() => { this.active--; this.pump() })
    }
  }
  activate = () => { this.stopped = false; this.pump() }
  dispose = () => { this.stopped = true; [...this.all].forEach(task => task.cancel()); this.pending = [] }
}

export function useWorkspaceMedia() {
  const user = useAuthStore(state => state.user)
  const token = useAuthStore(state => state.token)
  const allowed = user?.role === 'photographer' && !!token
  const scope = `${user?.id ?? 0}:${token ?? ''}`
  const media = useMemo(() => {
    void scope
    return { pool: new ThumbnailPool(allowed, 2), metadata: new WorkspaceMetadataQueue() }
  }, [allowed, scope])
  useEffect(() => {
    media.pool.activate(); media.metadata.activate()
    return () => { media.pool.dispose(); media.metadata.dispose() }
  }, [media])
  return { ...media, allowed, userId: user?.id ?? 0 }
}
