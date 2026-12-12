import { useState } from 'react'
import axios from 'axios'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { listRenditions, renditionPending, retryRendition, type RenditionState } from '@/api/photoRenditions'
import { listOrders } from '@/api/orders'
import { loadCatalog } from '@/api/photoCatalog'
import { imageErrorMessage } from '@/api/imageEdit'
import { Layout } from '@/components/Layout'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { RenditionPreview } from '@/components/delivery-library/RenditionPreview'
import { RenditionCard } from '@/components/delivery-library/RenditionCard'
import { useRenditionMediaPool } from '@/components/delivery-library/useRenditionMediaPool'
import { renditionStates } from '@/components/delivery-library/renditionLabels'
import { Button, EmptyState, ErrorState, Icon, LoadingState, Modal } from '@/components/ui'
import { useAuthStore } from '@/stores/auth'
import { orderReturn, withBusinessReturn } from '@/utils/businessNavigation'
import '@/components/delivery-library/rendition-gallery.css'

function libraryReadError(error: unknown): string {
  if (axios.isAxiosError(error) && (!error.response || error.response.status >= 500)) return '成品库读取失败，请检查连接后重试'
  return imageErrorMessage(error)
}

export function DeliveryLibraryPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [search, setSearch] = useSearchParams()
  const user = useAuthStore(s => s.user), token = useAuthStore(s => s.token)
  const orderId = id === undefined ? undefined : Number(id)
  const returnTo = orderId ? orderReturn(search.get('returnTo'), orderId) : '/orders'
  const stateValue = search.get('state') ?? ''
  const validState = !stateValue || Object.hasOwn(renditionStates, stateValue)
  const state = stateValue ? stateValue as RenditionState : undefined
  const view = search.get('view') === 'list' ? 'list' : 'grid'
  const allowed = !!token && user?.role === 'photographer' && (orderId === undefined || (Number.isSafeInteger(orderId) && orderId > 0))
  const scope = `${user?.id}:${token}:${orderId ?? 'all'}:${stateValue}`
  const [previewState, setPreview] = useState<{ scope: string; id: number }>()
  const previewId = previewState?.scope === scope ? previewState.id : undefined
  const pool = useRenditionMediaPool(scope, allowed && validState)
  const client = useQueryClient()
  const orders = useQuery({ queryKey: ['rendition-orders', user?.id], queryFn: listOrders, enabled: allowed, retry: false })
  const order = orders.data?.find(value => value.id === orderId)
  const retry = useMutation({ mutationFn: retryRendition,
    onSuccess: () => { void client.invalidateQueries({ queryKey: ['rendition-library', user?.id] }) } })
  const query = useInfiniteQuery({ queryKey: ['rendition-library', user?.id, orderId, state],
    queryFn: ({ pageParam, signal }) => listRenditions(orderId, signal, undefined, pageParam, state),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: page => page.length === 50 ? page.at(-1)?.id : undefined,
    enabled: allowed && validState, retry: false,
    refetchInterval: q => q.state.status === 'error' ? false : q.state.data?.pages.some(page => page.some(renditionPending)) ? 1500 : false })
  const items = [...new Map((query.data?.pages.flat() ?? []).map(row => [row.id, row])).values()]
  const preview = items.find(row => row.id === previewId)
  const firstPhoto = useQuery({ queryKey: ['rendition-first-photo', user?.id, orderId],
    queryFn: ({ signal }) => loadCatalog(orderId!, null, signal),
    enabled: allowed && validState && !!orderId && query.isSuccess && items.length === 0 && !state, retry: false })
  const changeFilter = (key: string, value: string) => {
    const next = new URLSearchParams(search); if (value) next.set(key, value); else next.delete(key)
    setSearch(next, { replace: true })
  }
  const selectOrder = (value: string) => navigate(`${value ? `/orders/${value}/delivery-library` : '/delivery-library'}${search.size ? `?${search}` : ''}`)
  const openEditor = () => {
    const photo = firstPhoto.data?.items[0]
    navigate(photo ? `/orders/${orderId}/photos/${photo.id}/edit?from=order` : `/orders/${orderId}`)
  }
  return <Layout><div className="workspace-redesign-page workspace-renditions-page">
    <WorkspaceHeader title="成品库" description={orderId ? `订单 #${orderId} 的成品与版本` : '已保存的私有版本，正式交付需另行确认。'}
      actions={orderId ? <><Link className="workspace-secondary-link" to={returnTo}>返回订单</Link>
        {order && ['WAITING_DELIVERY', 'DELIVERED', 'ARCHIVED'].includes(order.status) && <Link className="workspace-action-link" to={withBusinessReturn(`/orders/${orderId}/delivery`, returnTo)}>正式交付管理 →</Link>}</> : undefined} />
    <section className="rendition-workspace" aria-label="私有交付库">
      {allowed && <div className="rendition-filter-toolbar">
        <label>订单<select aria-label="订单" value={orderId ?? ''} onChange={event => selectOrder(event.target.value)}>
          <option value="">全部订单</option>
          {orderId && !orders.data?.some(value => value.id === orderId) && <option value={orderId}>订单 #{orderId}</option>}
          {orders.data?.map(value => <option key={value.id} value={value.id}>订单 #{value.id}</option>)}
        </select></label>
        <label>生成状态<select aria-label="生成状态" value={validState ? stateValue : ''} onChange={event => changeFilter('state', event.target.value)}>
          <option value="">全部状态</option>{Object.entries(renditionStates).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <div className="rendition-view-switch" role="group" aria-label="浏览方式">
          <Button density="compact" variant="gray" aria-pressed={view === 'grid'} leftIcon={<Icon name="grid" />} onClick={() => changeFilter('view', '')}>网格</Button>
          <Button density="compact" variant="gray" aria-pressed={view === 'list'} leftIcon={<Icon name="list" />} onClick={() => changeFilter('view', 'list')}>列表</Button>
        </div>
      </div>}
      <div className="rendition-collection-context"><p>{order && ['DELIVERED', 'ARCHIVED'].includes(order.status) ? '订单已正式交付 · 此处保留私有版本' : '平台保存的成品 · 正式交付需另行确认'}</p>
        {query.isSuccess && <span>已加载 {items.length}{query.hasNextPage ? '+' : ''} 个版本</span>}</div>
      {orders.isError && allowed && <p role="alert">订单筛选加载失败 <Button density="compact" variant="plain" onClick={() => { void orders.refetch() }}>重试订单筛选</Button></p>}
      {retry.isError && <p role="alert">{imageErrorMessage(retry.error)}</p>}
      {!allowed ? <ErrorState title="仅订单摄影师可访问交付库" />
        : !validState ? <ErrorState title="生成状态筛选无效" onRetry={() => changeFilter('state', '')} />
          : query.isPending ? <LoadingState label="正在读取交付库" />
            : query.isError && !items.length ? <ErrorState title={libraryReadError(query.error)} onRetry={() => { void query.refetch() }} />
              : !items.length ? state ? <EmptyState title="没有符合条件的成品" description="当前订单范围内没有此生成状态的版本。" action={{ label: '清除状态筛选', onClick: () => changeFilter('state', '') }} />
                : <EmptyState title="交付库暂无成品" description="完成修图后保存至交付库，照片和版本会出现在这里。草稿不会自动生成成品。"
                  action={{ label: orderId ? firstPhoto.data?.items.length ? '开始修图' : '返回订单' : '选择订单开始修图', onClick: orderId ? openEditor : () => navigate('/orders') }} />
                : <div className="rendition-photo-collection" data-view={view} data-count={items.length === 1 ? 'single' : 'multiple'}>{items.map(row => <RenditionCard key={row.id} row={row} pool={pool}
                  canDeliver={orders.data?.find(value => value.id === row.order_id)?.status === 'WAITING_DELIVERY'}
                  retryBusy={retry.isPending} retrying={retry.isPending && retry.variables?.id === row.id} onRetry={() => retry.mutate(row)} onOpen={() => setPreview({ scope, id: row.id })} />)}</div>}
      {query.hasNextPage && <div className="rendition-more"><Button variant="gray" density="compact" disabled={query.isFetchingNextPage} loading={query.isFetchingNextPage}
        onClick={() => { void query.fetchNextPage() }}>加载更多版本</Button></div>}
      {query.isFetchNextPageError && <p role="alert">更多版本读取失败，可重试。</p>}
      {preview && <Modal isOpen onClose={() => setPreview(undefined)} title={`照片 ${preview.photo_id} · V${preview.version_no}`} size="lg">
        <RenditionPreview key={preview.id} row={preview} />
        <p className="rendition-modal-caption">订单 #{preview.order_id} · 已保存成品 · {preview.width} × {preview.height}</p>
      </Modal>}
    </section>
  </div></Layout>
}
