import { useCallback, useEffect, useRef, useState } from 'react'
import { extractErrorMessage } from '@/api/auth'

/** Cancels route/mode changes and ignores late responses even if transport ignores abort. */
export function useAuthRequest() {
  const active = useRef<AbortController | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => () => { active.current?.abort(); active.current = null }, [])
  const cancel = useCallback(() => {
    active.current?.abort()
    active.current = null
    setLoading(false)
    setError('')
  }, [])
  const run = useCallback(async <T,>(request: (signal: AbortSignal) => Promise<T>) => {
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setLoading(true)
    setError('')
    try {
      const result = await request(controller.signal)
      if (active.current === controller && !controller.signal.aborted) return result
    } catch (failure) {
      if (active.current === controller && !controller.signal.aborted) setError(extractErrorMessage(failure))
    } finally {
      if (active.current === controller) {
        active.current = null
        setLoading(false)
      }
    }
    return undefined
  }, [])
  return { run, cancel, loading, error, setError }
}
