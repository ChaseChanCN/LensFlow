import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { orderBusinessPath, rememberBusinessList } from '@/utils/businessNavigation'
import { useQuery } from '@tanstack/react-query'
import type { Order } from '@/api/orders'
import { loadCatalog } from '@/api/photoCatalog'
import { usePhotoVisibility } from '@/components/order-photos/useOrderPhotoResources'
import { useThumbnail } from '@/components/photo-library/useThumbnail'
import type { ThumbnailPool } from '@/components/photo-library/ThumbnailPool'
import { Button } from '@/components/ui'
import { workflowFor, workspaceDate } from '@/utils/orderWorkflow'
import type { useWorkspaceMedia } from './useWorkspaceMedia'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { hasOrderPhotoWriteAccess } from '@/api/business'

export function OrderWorkItem({ order, media, compact = false }: { order: Order; media: ReturnType<typeof useWorkspaceMedia>; compact?: boolean }) {
  const workflow = workflowFor(order)
  const location = useLocation()
  const source = location.pathname + location.search
  const remember = () => rememberBusinessList(source)
  const business = useBusinessSession()
  const canWrite = !business.isPending && !business.isError && hasOrderPhotoWriteAccess(business.data, order)
  const action = canWrite ? workflow.action : { label: '查看订单', to: `/orders/${order.id}` }
  const { ref, visible } = usePhotoVisibility()
  const summary = useQuery({
    queryKey: ['workspace-order-summary', media.userId, order.id],
    queryFn: ({ signal }) => media.metadata.run(owned => loadCatalog(order.id, null, owned), signal),
    enabled: media.allowed && visible, staleTime: 60000, retry: false, refetchOnWindowFocus: false,
  })
  const invalid = !!summary.data && (summary.data.items.some(item => item.orderId !== order.id) || new Set(summary.data.items.map(item => item.id)).size !== summary.data.items.length)
  const photo = invalid ? undefined : summary.data?.items[0]
  const count = invalid ? '照片归属无效' : summary.data ? `${summary.data.items.length}${summary.data.hasMore ? '+' : ''} 张照片`
    : !media.allowed ? '照片信息未读取' : summary.isError ? '照片信息暂不可用' : '正在读取照片'
  return <article ref={ref} className={`workspace-order-item${compact ? ' is-compact' : ''}`} aria-label={`订单 #${order.id}`}>
    <div className="workspace-order-cover">
      {photo && visible && media.allowed ? <CoverPhoto id={photo.id} orderId={order.id} pool={media.pool} size={compact ? 256 : 512} />
        : <div className={`workspace-cover-placeholder${summary.isPending && media.allowed ? ' is-loading' : ''}`}>
          <span aria-hidden="true">{String(order.id).padStart(2, '0')}</span>
          <small>{summary.isError || invalid ? '封面暂不可用' : summary.data ? '暂无照片' : '照片封面'}</small>
        </div>}
    </div>
    <div className="workspace-order-content">
      <div className="workspace-order-identity"><h3><Link to={orderBusinessPath(order.id, `/orders/${order.id}`, source)} onClick={remember}>订单 #{order.id}</Link></h3><span className="workspace-order-stage">{workflow.stage}</span></div>
      <p className="workspace-order-description">{canWrite ? workflow.description : '查看订单当前进度与已授权照片。'}</p>
      <div className="workspace-order-metadata"><span role={invalid ? 'alert' : undefined}>{count}</span><span>更新于 {workspaceDate(order.updated_at || order.created_at)}</span></div>
      <div className="workspace-order-actions"><Link className="workspace-action-link" to={orderBusinessPath(order.id, action.to, source)} onClick={remember}>{action.label}<span aria-hidden="true">↗</span></Link>
        {(summary.isError || invalid) && <Button variant="plain" density="compact" onClick={() => { void summary.refetch() }}>重试照片信息</Button>}
      </div>
    </div>
  </article>
}

function CoverPhoto({ id, orderId, pool, size }: { id: number; orderId: number; pool: ThumbnailPool; size: 256 | 512 }) {
  const state = useThumbnail(pool, id, size)
  const [failedUrl, setFailedUrl] = useState<string>()
  const failed = state.status === 'error' || (!!state.url && failedUrl === state.url)
  return state.url && !failed ? <img src={state.url} alt={`订单 #${orderId} 照片封面`} loading="lazy" onError={() => setFailedUrl(state.url)} />
    : <div className="workspace-cover-placeholder"><small>{failed ? '封面加载失败' : '正在加载照片'}</small>
      {failed && <Button variant="plain" density="compact" aria-label={`重试订单 #${orderId} 封面`} onClick={() => { setFailedUrl(undefined); pool.retry(id, size, true) }}>重试</Button>}
    </div>
}
