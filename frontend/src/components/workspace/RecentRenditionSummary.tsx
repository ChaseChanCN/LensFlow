import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { listRenditions } from '@/api/photoRenditions'
import { Button } from '@/components/ui'
import { workspaceDate } from '@/utils/orderWorkflow'
import { useAuthStore } from '@/stores/auth'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { hasPhotographerCapability } from '@/api/business'

export function RecentRenditionSummary({ compact = false }: { compact?: boolean }) {
  const user = useAuthStore(state => state.user), token = useAuthStore(state => state.token)
  const business = useBusinessSession()
  const enabled = !!token && !business.isPending && !business.isError && hasPhotographerCapability(business.data)
  const query = useQuery({ queryKey: ['workspace-latest-rendition', user?.id, business.data?.company?.id, business.data?.membership?.role],
    queryFn: ({ signal }) => listRenditions(undefined, signal, undefined, undefined, 'ready'), enabled, retry: false, staleTime: 0, refetchOnWindowFocus: false })
  if (!enabled) return null
  const latest = query.data?.[0]
  return <section className={compact ? 'dashboard-rendition-note' : 'workspace-saved-summary'} aria-label="最近成品">{!compact && <h2>最近成品</h2>}
    {query.isPending ? <p role="status">正在检查已保存成品</p> : query.isError ? <p role="alert">成品信息暂不可用 <Button variant="plain" density="compact" onClick={() => { void query.refetch() }}>重试成品信息</Button></p>
      : latest ? <><p>照片 #{latest.photo_id} · V{latest.version_no}<span>订单 #{latest.order_id} · {workspaceDate(latest.updated_at)}</span></p>
        <Link to={`/orders/${latest.order_id}/delivery-library?state=ready`}>查看成品 →</Link></> : <p>{compact ? '尚无已保存成品 · 从订单选择照片开始修图。' : '尚未保存成品，修图完成后可保存至交付库。'}</p>}
  </section>
}
