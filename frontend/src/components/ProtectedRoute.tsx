import { type ReactNode, useEffect, useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { safeBusinessReturn } from '@/utils/businessNavigation'
import { useAuthStore } from '@/stores/auth'
import { getMe } from '@/api/auth'
import { ErrorState, LoadingState } from '@/components/ui'

interface ProtectedRouteProps {
  children: ReactNode
}

export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { user, token, verifiedToken } = useAuthStore()
  const location = useLocation()
  const [failure, setFailure] = useState<{ token: string; attempt: number } | null>(null)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!token || token === verifiedToken) return
    const controller = new AbortController()
    const expected = token
    getMe(controller.signal).then(current => {
      if (controller.signal.aborted || useAuthStore.getState().token !== expected) return
      if (!Number.isSafeInteger(current.id) || current.id <= 0 || !['client', 'photographer', 'admin'].includes(current.role)) throw new Error('invalid user')
      useAuthStore.getState().setSession(current, expected)
    }).catch(error => {
      if (controller.signal.aborted || useAuthStore.getState().token !== expected) return
      if (error?.response?.status === 401) useAuthStore.getState().logout()
      else setFailure({ token: expected, attempt })
    })
    return () => controller.abort()
  }, [token, verifiedToken, attempt])

  if (!token) {
    return <Navigate to={`/login?returnTo=${encodeURIComponent(safeBusinessReturn(location.pathname + location.search, '/dashboard'))}`} replace />
  }

  if (verifiedToken !== token || !user) {
    return failure?.token === token && failure.attempt === attempt
      ? <ErrorState title="暂时无法核验登录状态" onRetry={() => setAttempt(value => value + 1)} />
      : <LoadingState label="正在核验登录状态" />
  }

  return <>{children}</>
}
