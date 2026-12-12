import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams, useNavigate } from 'react-router-dom'
import { listOrders, type Order } from '@/api/orders'
import { Layout } from '@/components/Layout'
import { Button, EmptyState, ErrorState, Input, LoadingState } from '@/components/ui'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { workflowFor, workspaceDate } from '@/utils/orderWorkflow'
import { useAuthStore } from '@/stores/auth'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { hasOrderPhotoWriteAccess } from '@/api/business'
import { businessListPosition, rememberBusinessList, orderBusinessPath, rememberOrderContext, withBusinessReturn } from '@/utils/businessNavigation'
import { filterOrderList, orderListSorts, type OrderListSort } from '@/utils/orderList'
import { useWorkspaceMedia } from '@/components/workspace/useWorkspaceMedia'
import { loadCatalog } from '@/api/photoCatalog'
import { useThumbnail } from '@/components/photo-library/useThumbnail'
import type { ThumbnailPool } from '@/components/photo-library/ThumbnailPool'
import { usePhotoVisibility } from '@/components/order-photos/useOrderPhotoResources'
import axios from 'axios'
import { Select, DropdownMenu } from '@/components/controls'
import '@/components/controls/controls.css'

const FILTERS = [{ value: 'all', label: '全部' }, { value: 'active', label: '进行中' }, { value: 'delivery', label: '待交付' }, { value: 'finished', label: '已结束' }] as const
export function OrdersPage() {
  const user = useAuthStore(state => state.user)
  const business = useBusinessSession()
  const media = useWorkspaceMedia()
  const [search, setSearch] = useSearchParams()
  const filter = FILTERS.find(item => item.value === search.get('stage'))?.value ?? 'all'
  const term = (search.get('q') ?? '').slice(0, 100)
  const sort = orderListSorts.includes(search.get('sort') as OrderListSort) ? search.get('sort') as OrderListSort : 'updated'
  const listPath = `/orders${search.size ? `?${search}` : ''}`
  const [limits, setLimits] = useState<Record<string, number>>(() => ({ [listPath]: businessListPosition(listPath)?.visible ?? 12 }))
  const query = useQuery({ queryKey: ['orders', user?.id], queryFn: listOrders, retry: false })
  const orders = query.data ?? []
  const filtered = filterOrderList(orders, filter, term, sort)
  const limit = limits[listPath] ?? businessListPosition(listPath)?.visible ?? 12
  useEffect(() => {
    if (!query.isSuccess) return
    const saved = businessListPosition(listPath)
    const frame = saved?.y ? requestAnimationFrame(() => window.scrollTo({ top: saved.y })) : undefined
    return () => { if (frame !== undefined) cancelAnimationFrame(frame) }
  }, [listPath, query.isSuccess])
  const change = (key: string, value: string, replace = false) => {
    const next = new URLSearchParams(search)
    if (!value || (key === 'stage' && value === 'all') || (key === 'sort' && value === 'updated')) next.delete(key); else next.set(key, value)
    setSearch(next, { replace })
  }
  const clear = () => { const next = new URLSearchParams(search); next.delete('q'); next.delete('stage'); setSearch(next) }
  return <Layout><div className="workspace-redesign-page pro-orders">
    <WorkspaceHeader title="订单"
      description={business.data?.membership?.role === 'staff' ? '本公司业务 · 只读' : business.data?.membership?.role === 'company_admin' ? '本公司及本人已授权的历史订单' : '本人已授权的订单'}
      actions={<Link className="workspace-secondary-link" to="/bookings">查看预约</Link>} />
    <section className="pro-order-collection" aria-label="订单管理工作区">
      <div className="pro-order-toolbar"><div className="pro-filter-tabs" role="group" aria-label="订单阶段筛选">{FILTERS.map(item => <Button key={item.value} variant="plain" density="compact" aria-pressed={filter === item.value} onClick={() => change('stage', item.value)}>{item.label}</Button>)}</div>
        <Button variant="plain" density="compact" loading={query.isFetching} onClick={() => { void query.refetch() }}>刷新订单</Button></div>
      <div className="pro-order-search"><Input label="搜索已读取的订单" type="search" placeholder="订单、预约或摄影师编号" value={term} maxLength={100} onChange={event => change('q', event.target.value, true)} />
        <div className="pro-order-sort-wrapper">
          <span>排序</span>
          <Select
            options={[
              { value: 'updated', label: '最近更新' },
              { value: 'created', label: '最近创建' },
              { value: 'id_desc', label: '订单编号降序' },
              { value: 'id_asc', label: '订单编号升序' }
            ]}
            value={sort}
            onChange={value => change('sort', value)}
            aria-label="订单排序"
          />
        </div>
      </div>
      {query.isPending ? <LoadingState label="正在加载订单" /> : query.isError ? <ErrorState title="订单加载失败" onRetry={() => { void query.refetch() }} /> : <>
        <p className="pro-result-summary" role="status">已读取 {orders.length} 个授权订单 · 当前符合 {filtered.length} 个{term ? ' · 搜索仅作用于已读取数据' : ''}</p>
        <div className="pro-order-columns pro-order-columns-with-cover" aria-hidden="true"><span>封面</span><span>订单 / 关联预约</span><span>当前阶段</span><span>摄影师</span><span>下一步</span><span>最近更新</span><span>操作</span></div>
        {!orders.length ? <EmptyState title="暂无订单" description="客户预约经确认后，在这里生成对应订单。" action={{ label: '查看待处理预约', onClick: () => { window.location.assign('/bookings?status=pending') } }} />
          : !filtered.length ? <EmptyState title="没有符合筛选的订单" description="可以调整阶段或编号，查看已读取的其他订单。" action={{ label: '清除阶段筛选', onClick: clear }} />
            : <div className="pro-order-rows" aria-label="订单工作列表">{filtered.slice(0, limit).map(order => <OrderRow key={order.id} order={order} source={listPath} writable={!business.isPending && !business.isError && business.data?.user.id === user?.id && hasOrderPhotoWriteAccess(business.data, order)} media={media} />)}</div>}
        {filtered.length > 12 && <div className="pro-order-pagination"><p>显示 {Math.min(limit, filtered.length)} / {filtered.length} 个订单</p>{filtered.length > limit && <Button density="compact" variant="gray" onClick={() => { rememberBusinessList(listPath, limit + 12); setLimits(value => ({ ...value, [listPath]: limit + 12 })) }}>加载更多订单</Button>}</div>}
      </>}
    </section>
  </div></Layout>
}

function OrderRow({ order, source, writable, media }: { order: Order; source: string; writable: boolean; media: ReturnType<typeof useWorkspaceMedia> }) {
  const navigate = useNavigate()
  const flow = workflowFor(order)
  const detailAction = { label: '查看订单', to: '/orders/' + order.id }
  const action = writable ? flow.action : detailAction
  const remember = () => {
    rememberBusinessList(source)
    rememberOrderContext(order.id, withBusinessReturn(`/orders/${order.id}`, source))
  }

  const { ref, visible } = usePhotoVisibility()

  // 加载订单照片封面
  const summary = useQuery({
    queryKey: ['workspace-order-summary', media.userId, order.id],
    queryFn: ({ signal }) => media.metadata.run(owned => loadCatalog(order.id, null, owned), signal),
    enabled: media.allowed && visible,
    staleTime: 60000, retry: false, refetchOnWindowFocus: false,
  })
  const invalid = !!summary.data && (summary.data.items.some(item => item.orderId !== order.id) || new Set(summary.data.items.map(item => item.id)).size !== summary.data.items.length)
  const firstPhoto = invalid ? undefined : summary.data?.items[0]
  const hasPhotos = !!firstPhoto

  // 智能主操作：有照片且有编辑权限 → 进入修图，否则查看订单
  const canEdit = writable && hasPhotos && flow.active
  const fallbackAction = writable && summary.isSuccess && !invalid && !hasPhotos && flow.group === 'processing'
    ? { label: '上传照片', to: '/orders/' + order.id + '/upload' } : action
  const primaryAction = canEdit ? '进入修图' : fallbackAction.label
  const editorPath = orderBusinessPath(order.id, '/orders/' + order.id + '/photos/' + firstPhoto?.id + '/edit?from=order', source)
  const primaryPath = canEdit ? editorPath : orderBusinessPath(order.id, fallbackAction.to, source)
  const go = (target: string) => { remember(); navigate(orderBusinessPath(order.id, target, source)) }
  const moreActions = [
    ...(hasPhotos && writable ? [
      ...(flow.active ? [{ label: '进入修图', onClick: () => { remember(); navigate(editorPath) } }] : []),
      // The library query is reserved for catalog filters; keep parent context in its existing session memory.
      { label: '打开照片图库', onClick: () => { remember(); navigate('/orders/' + order.id + '/library') } },
    ] : []),
    { label: '订单详情', onClick: () => go('/orders/' + order.id) },
    ...(hasPhotos && writable ? [{ label: '查看分析结果', onClick: () => go('/orders/' + order.id + '/analysis') }] : []),
    ...(writable && flow.group === 'delivery' ? [{ label: '准备交付', onClick: () => go('/orders/' + order.id + '/delivery') }] : []),
  ]
  const denied = axios.isAxiosError(summary.error) && summary.error.response?.status === 403

  return <article ref={ref} className="pro-order-row pro-order-row-with-cover" aria-label={`订单 #${order.id}`} data-cursor-card>
    {/* 照片封面 */}
    <div className="pro-order-cover" data-has-photo={hasPhotos && media.allowed && visible}>
      {firstPhoto && media.allowed && visible ? (
        <OrderCoverPhoto id={firstPhoto.id} orderId={order.id} pool={media.pool} />
      ) : (
        <div className="pro-cover-placeholder">
          <small role={invalid || denied ? 'alert' : undefined}>{!media.allowed ? '照片信息未读取' : !visible ? '照片封面' : denied ? '无照片访问权限' : invalid ? '照片归属无效' : summary.isError ? '照片请求失败' : summary.isSuccess ? '暂无照片' : '正在读取照片'}</small>
          {media.allowed && (summary.isError || invalid) && <Button variant="plain" density="compact" aria-label={'重试订单 #' + order.id + ' 照片信息'} onClick={() => { void summary.refetch() }}>重试</Button>}
        </div>
      )}
    </div>

    {/* 订单信息 */}
    <div className="pro-order-info">
      <div className="pro-order-id"><h2><Link onClick={remember} to={orderBusinessPath(order.id, `/orders/${order.id}`, source)}>订单 #{order.id}</Link></h2><span>关联预约 #{order.booking_id}{order.company_id === null ? ' · 本人历史' : ''}</span></div>
      <div data-label="当前阶段"><span className={`pro-stage-dot ${flow.active ? 'is-active' : ''}`} aria-hidden="true" />{flow.stage}</div>
      <div data-label="摄影师">#{order.photographer_id}</div>
      <div className="pro-order-next" data-label="下一步">{writable ? canEdit ? '打开订单照片，继续图片编辑。' : flow.description : '当前账号对此订单只有读取权限；请联系管理员核对归属。'}</div>
      <div className="pro-order-date" data-label="最近更新"><time dateTime={order.updated_at || order.created_at}>{workspaceDate(order.updated_at || order.created_at)}</time></div>

      {/* 主操作 + 更多操作菜单 */}
      <div className="pro-order-actions">
        <Link
          className="workspace-action-link workspace-action-primary"
          onClick={remember}
          to={primaryPath}
        >
          {primaryAction} <span aria-hidden="true">→</span>
        </Link>
        {moreActions.length > 0 && (
          <DropdownMenu items={moreActions} aria-label={`订单 #${order.id} 更多操作`}>
            <span className="pro-order-more-trigger">
              更多 <span aria-hidden="true">▾</span>
            </span>
          </DropdownMenu>
        )}
      </div>
    </div>
  </article>
}

function OrderCoverPhoto({ id, orderId, pool }: { id: number; orderId: number; pool: ThumbnailPool }) {
  const state = useThumbnail(pool, id, 256)
  const [failedUrl, setFailedUrl] = useState<string>()
  const failed = state.status === 'error' || (!!state.url && failedUrl === state.url)

  return state.url && !failed ? (
    <img src={state.url} alt={`订单 #${orderId} 照片封面`} loading="lazy" onError={() => setFailedUrl(state.url)} />
  ) : (
    <div className="pro-cover-placeholder">
      <small>{failed ? state.error === '没有权限读取这张照片' ? '无照片访问权限' : '封面加载失败' : '正在加载照片'}</small>
      {failed && <Button variant="plain" density="compact" aria-label={'重试订单 #' + orderId + ' 封面'} onClick={() => { setFailedUrl(undefined); pool.retry(id, 256, true) }}>重试</Button>}
    </div>
  )
}
