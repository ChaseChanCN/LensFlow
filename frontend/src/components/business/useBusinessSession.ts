import { useQuery, useQueryClient } from '@tanstack/react-query'
import { getBusinessSession, type BusinessSession } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

export function useBusinessSession() {
  const client = useQueryClient()
  const user = useAuthStore(state => state.user)
  const token = useAuthStore(state => state.token)
  const verifiedToken = useAuthStore(state => state.verifiedToken)
  const queryKey = ['business-session', user?.id, token] as const
  return useQuery({
    queryKey,
    queryFn: async ({ signal }) => {
      const previous = client.getQueryData<BusinessSession>(queryKey)
      const current = await getBusinessSession(signal)
      if (signal.aborted || useAuthStore.getState().token !== token) throw new DOMException('Session changed', 'AbortError')
      if (current.user?.id !== user?.id) throw new Error('公司会话身份与当前登录不一致')
      if (current.user.role !== user?.role) useAuthStore.getState().setUser(current.user)
      if (previous && businessScope(previous) !== businessScope(current)) {
        const privateQueries = { predicate: (query: { queryKey: readonly unknown[] }) => !['business-session', 'public-companies'].includes(String(query.queryKey[0])) }
        await client.cancelQueries(privateQueries)
        void client.resetQueries(privateQueries)
      }
      return current
    },
    enabled: !!token && token === verifiedToken && !!user,
    staleTime: 15_000,
    refetchOnWindowFocus: true,
    retry: false,
  })
}

function businessScope(session: BusinessSession): string {
  return JSON.stringify([session.user.id, session.user.role, session.company?.id, session.company?.status,
    session.membership?.id, session.membership?.company_id, session.membership?.user_id,
    session.membership?.role, session.membership?.status, session.membership?.is_photographer,
    session.membership?.is_bookable, session.legacy_access_available])
}

