import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { loadCatalog } from '@/api/photoCatalog'
import { hasOrderPhotoWriteAccess } from '@/api/business'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { usePhotoVisibility } from '@/components/order-photos/useOrderPhotoResources'
import { useThumbnail } from '@/components/photo-library/useThumbnail'
import { Button } from '@/components/ui'
import { orderBusinessPath, rememberBusinessList, rememberOrderContext, withBusinessReturn } from '@/utils/businessNavigation'
import type { DashboardTask } from '@/utils/dashboardTasks'
import type { useWorkspaceMedia } from './useWorkspaceMedia'
import { ConsoleIcon } from './ConsoleIcon'

export function DashboardOrderTask({ task, media, editable = true, returnTo = '/dashboard' }: { task: DashboardTask; media: ReturnType<typeof useWorkspaceMedia>; editable?: boolean; returnTo?: string }) {
  const { order } = task
  const business = useBusinessSession()
  const { ref, visible } = usePhotoVisibility()
  const query = useQuery({ queryKey: ['workspace-order-summary', media.userId, order.id],
    queryFn: ({ signal }) => media.metadata.run(owned => loadCatalog(order.id, null, owned), signal),
    enabled: media.allowed && visible, retry: false, staleTime: 60000, refetchOnWindowFocus: false })
  const invalid = !!query.data && (query.data.items.some(photo => photo.orderId !== order.id) || new Set(query.data.items.map(photo => photo.id)).size !== query.data.items.length)
  const photo = invalid ? undefined : query.data?.items[0]
  const writable = editable && !business.isPending && !business.isError && business.data?.user.id === media.userId && hasOrderPhotoWriteAccess(business.data, order)
  const edit = writable && photo && ['WAITING_UPLOAD', 'ANALYZING', 'WAITING_REVIEW', 'WAITING_RETOUCH', 'RETOUCHING'].includes(order.status)
  const action = edit ? { label: '进入修图', to: `/orders/${order.id}/photos/${photo.id}/edit?from=order` } : writable ? task.action : { label: '查看订单', to: `/orders/${order.id}` }
  const remember = () => { rememberBusinessList(returnTo); rememberOrderContext(order.id, withBusinessReturn(`/orders/${order.id}`, returnTo)) }
  return <li className="dashboard-task" data-cursor-card>
    <div ref={ref} className="dashboard-task-cover">{photo && media.allowed
      ? <TaskCover id={photo.id} media={media} />
      : <span title={query.isError || invalid ? '封面不可用' : query.isSuccess ? '暂无照片' : '照片封面'}><ConsoleIcon name="image" size={16} /></span>}</div>
    <div className="dashboard-task-copy"><h3>订单 #{order.id}<span>{task.stage}{task.source === 'legacy' ? ' · 本人历史' : ''}</span></h3><p>{edit ? '照片已就绪，继续处理画面。' : task.description}</p>
      {(query.isError || invalid) && <Button variant="plain" density="compact" onClick={() => { void query.refetch() }}>{invalid ? '核对照片归属' : '重试照片信息'}</Button>}</div>
    <Link className="workspace-action-link" to={orderBusinessPath(order.id, action.to, returnTo)} onClick={remember}>{action.label} <ConsoleIcon name="arrow" size={16} /></Link>
  </li>
}
function TaskCover({ id, media }: { id: number; media: ReturnType<typeof useWorkspaceMedia> }) {
  const image = useThumbnail(media.pool, id, 256)
  const [failed, setFailed] = useState<string>()
  if (image.url && failed !== image.url) return <img src={image.url} alt="订单照片缩略图" loading="lazy" onError={() => setFailed(image.url)} />
  return image.status === 'error' || failed ? <button type="button" aria-label="重试订单封面" onClick={() => { setFailed(undefined); media.pool.retry(id, 256, true) }}>封面不可用<br />重试</button> : <span>加载中</span>
}
