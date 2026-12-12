import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useAuthStore } from '@/stores/auth'

/** All private cached responses belong to the current authenticated session. */
export function AuthQueryBoundary() {
  const client = useQueryClient()
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined
    function scheduleExpiry(token: string | null) {
      clearTimeout(timer)
      if (!token) return
      try {
        const part = token.split('.')[1]
        const payload = JSON.parse(atob(part.replace(/-/g, '+').replace(/_/g, '/'))) as { exp?: number }
        if (typeof payload.exp !== 'number' || !Number.isFinite(payload.exp)) return
        const remaining = payload.exp * 1000 - Date.now()
        timer = setTimeout(() => {
          if (useAuthStore.getState().token !== token) return
          if (remaining > 2_147_483_647) scheduleExpiry(token)
          else useAuthStore.getState().logout()
        }, Math.min(2_147_483_647, Math.max(0, remaining)))
      } catch {
        // Parsing expiry is only a local UX hint. /auth/me validates credentials.
      }
    }
    scheduleExpiry(useAuthStore.getState().token)
    const unsubscribe = useAuthStore.subscribe((current, previous) => {
      if (current.token !== previous.token || current.user?.id !== previous.user?.id || current.user?.role !== previous.user?.role) {
        void client.cancelQueries()
        client.clear()
      }
      if (current.token !== previous.token) scheduleExpiry(current.token)
    })
    function externalSessionChange(event: StorageEvent) {
      if (event.key !== null && !['access_token', 'user'].includes(event.key)) return
      const next = localStorage.getItem('access_token')
      if (next === useAuthStore.getState().token) return
      if (next) useAuthStore.getState().setToken(next)
      else useAuthStore.getState().logout()
    }
    window.addEventListener('storage', externalSessionChange)
    return () => { unsubscribe(); clearTimeout(timer); window.removeEventListener('storage', externalSessionChange) }
  }, [client])
  return null
}
