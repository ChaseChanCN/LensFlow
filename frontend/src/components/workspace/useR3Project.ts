import { useEffect } from 'react'
import { isAxiosError } from 'axios'
import { useQueries } from '@tanstack/react-query'
import { hasPersonalPhotoWorkAccess, type BusinessSession } from '@/api/business'
import type { Order } from '@/api/orders'
import { loadCatalog } from '@/api/photoCatalog'
import { classifyDashboardOrders, type DashboardScope } from '@/utils/dashboardTasks'
import { orderActivityTime } from '@/utils/orderWorkflow'
import type { useWorkspaceMedia } from './useWorkspaceMedia'
import type { R3Project } from './R3FeaturedProject'
type Media = ReturnType<typeof useWorkspaceMedia>
const editableStages = new Set(['WAITING_UPLOAD', 'ANALYZING', 'WAITING_REVIEW', 'WAITING_RETOUCH', 'RETOUCHING'])

/** Permission-filter before metadata reads; bounded to the six most recently active editable projects. */
function r3ProjectCandidates(orders: Order[], scope: DashboardScope | null, session?: BusinessSession) {
  if (!scope || scope.role === 'staff' || scope.role === 'legacy' || session?.user.id !== scope.userId) return []
  const tasks = classifyDashboardOrders(orders, scope)
  return tasks.action.filter(task => task.source === 'company'
    && editableStages.has(task.order.status) && hasPersonalPhotoWorkAccess(session, task.order))
    .sort((a, b) => orderActivityTime(b.order) - orderActivityTime(a.order) || b.order.id - a.order.id).slice(0, 6)
}
export function useR3Project(orders: Order[], scope: DashboardScope | null, session: BusinessSession | undefined, media: Media, onForbidden?: () => void) {
  const candidates = r3ProjectCandidates(orders, scope, session)
  const queries = useQueries({ queries: candidates.map(task => ({
    queryKey: ['workspace-order-summary', media.userId, task.order.id],
    queryFn: ({ signal }: { signal: AbortSignal }) => media.metadata.run(owned => loadCatalog(task.order.id, null, owned), signal),
    enabled: media.allowed && media.userId === scope?.userId, retry: false, staleTime: 60000, refetchOnWindowFocus: false,
  })) })
  const forbidden = queries.some(query => isAxiosError(query.error) && query.error.response?.status === 403)
  useEffect(() => { if (forbidden) onForbidden?.() }, [forbidden, onForbidden])
  let value: R3Project | undefined
  for (let i = 0; i < candidates.length; i++) {
    if (queries[i].isPending) break
    const photos = queries[i].data?.items
    if (photos?.length && photos.every(photo => photo.orderId === candidates[i].order.id) && new Set(photos.map(photo => photo.id)).size === photos.length) {
      value = { task: candidates[i], photo: photos[0] }; break
    }
  }
  return { value, loading: queries.some(query => query.isPending), failed: queries.some(query => query.isError), retry: () => { queries.filter(query => query.isError).forEach(query => { void query.refetch() }) } }
}
