import { useQuery } from '@tanstack/react-query'
import { listRenditions, renditionPending } from '@/api/photoRenditions'
import { useAuthStore } from '@/stores/auth'

/** Reuses authenticated rendition metadata; it never loads pixels or saves edits.
 * Missing history is unknown, not proof of an unsaved photo. Only confirmed
 * ready records are labelled, including older versions of the current draft.
 */
export function useRenditionIndicators(orderId: number, enabled: boolean) {
  const user = useAuthStore(state => state.user)
  const token = useAuthStore(state => state.token)
  return useQuery({
    queryKey: ['renditions', user?.id, orderId, 'sidebar-indicators'],
    queryFn: ({ signal }) => listRenditions(orderId, signal),
    enabled: enabled && !!token && user?.role === 'photographer' && Number.isSafeInteger(orderId) && orderId > 0,
    staleTime: 5000, retry: false,
    refetchInterval: query => query.state.data?.some(renditionPending) ? 1000 : false,
  })
}
