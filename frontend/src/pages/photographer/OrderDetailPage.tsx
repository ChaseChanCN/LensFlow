import { ORDER_STATUS_LABELS as STATUS_LABELS } from '@/utils/orderStatus'
import { workflowFor, workspaceDate } from '@/utils/orderWorkflow'
import { useAuthStore } from '@/stores/auth'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { hasOrderPhotoWriteAccess, hasOrderWriteAccess } from '@/api/business'
import axios from 'axios'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useParams, useNavigate, useLocation, useSearchParams } from 'react-router-dom'
import { safeBusinessReturn, businessReturnLabel, withBusinessReturn, rememberOrderContext } from '@/utils/businessNavigation'
import { getOrder, getOrderTimeline, updateOrderStatus, type OrderTimeline } from '@/api/orders'
import { Layout } from '@/components/Layout'
import { OrderPhotoManager } from '@/components/order-photos/OrderPhotoManager'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import type { OrderStatus } from '@/types'
import { extractErrorMessage } from '@/api/auth'
import { useEffect, useState } from 'react'
import { ListGroup, ListItem, Button, EmptyState, LoadingState, ErrorState, Spinner } from '@/components/ui'
import './order-detail-workspace.css'

const NEXT_ACTIONS: Partial<Record<OrderStatus, { status: OrderStatus; label: string; action: string }>> = {
  CONFIRMED: { status: 'WAITING_SHOOT', label: '开始拍摄', action: 'start_shoot' },
  WAITING_SHOOT: { status: 'WAITING_UPLOAD', label: '完成拍摄', action: 'shoot_done' },
  WAITING_RETOUCH: { status: 'RETOUCHING', label: '开始修图', action: 'start_retouch' },
  WAITING_DELIVERY: { status: 'DELIVERED', label: '前往正式交付', action: 'upload_delivery' },
  DELIVERED: { status: 'ARCHIVED', label: '归档', action: 'archive' },
}
const HISTORY_LABELS: Readonly<Record<string, string>> = {
  confirm_booking: '确认预约', start_shoot: '开始拍摄', shoot_done: '完成拍摄',
  upload_photos: '上传照片', analyze_photos: '分析照片', review_analysis: '复核分析',
  publish_selection: '发布选片集', submit_selection: '客户完成选片', start_retouch: '开始修图',
  upload_preview: '提交修图预览', confirm_retouch: '客户确认修图', upload_delivery: '正式交付', archive: '归档订单', cancel: '取消订单',
}

export function OrderDetailPage() {
  const user = useAuthStore(state => state.user)
  const business = useBusinessSession()
  const { id } = useParams<{ id: string }>()
  const orderId = Number(id)
  const valid = Number.isSafeInteger(orderId) && orderId > 0
  const navigate = useNavigate()
  const location = useLocation()
  const [search] = useSearchParams()
  const source = location.pathname + location.search
  const returnTo = safeBusinessReturn(search.get('returnTo'), '/orders')
  useEffect(() => { if (valid) rememberOrderContext(orderId, source) }, [orderId, source, valid])
  const queryClient = useQueryClient()
  const [error, setError] = useState('')
  const { data: order, isLoading, isError, error: orderError, refetch } = useQuery({
    queryKey: ['order', id, user?.id], queryFn: () => getOrder(orderId), enabled: valid,
  })
  const { data: timeline, isLoading: timelineLoading, isError: timelineError, refetch: refetchTimeline } = useQuery({
    queryKey: ['order-timeline', id, user?.id], queryFn: () => getOrderTimeline(orderId), enabled: valid,
  })
  const statusMutation = useMutation({
    mutationFn: (params: { status: OrderStatus; action: string }) => updateOrderStatus(orderId, params.status, params.action),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['order', id] })
      void queryClient.invalidateQueries({ queryKey: ['order-timeline', id] })
      void queryClient.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: err => setError(extractErrorMessage(err)),
  })
  const canWrite = !business.isPending && !business.isError && hasOrderWriteAccess(business.data, order)
  const canPhotoWrite = !business.isPending && !business.isError && hasOrderPhotoWriteAccess(business.data, order)
  if (!valid) return <Layout><ErrorState title="订单地址无效" /></Layout>
  if (isLoading) return <Layout><LoadingState label="正在加载订单" /></Layout>
  if (isError) {
    const status = axios.isAxiosError(orderError) ? orderError.response?.status : undefined
    return <Layout><ErrorState title={status === 403 ? '没有权限访问此订单' : status === 404 ? '订单不存在' : '订单加载失败'} onRetry={() => { void refetch() }} /></Layout>
  }
  if (!order) return <Layout><EmptyState title="订单不存在" /></Layout>
  if (order.id !== orderId) return <Layout><ErrorState title="订单响应与当前地址不匹配" /></Layout>
  const workflow = workflowFor(order)
  const action = NEXT_ACTIONS[order.status]
  const navigationAction = order.status === 'RETOUCHING' ? { label: '上传预览', to: `/orders/${order.id}/retouch` } : workflow.action
  const hasNavigationAction = !action && navigationAction.to !== `/orders/${order.id}`
  const stageActionAllowed = action ? (['start_retouch', 'upload_delivery'].includes(action.action) ? canPhotoWrite : canWrite) : canPhotoWrite
  const invalidTimeline = timeline?.some(entry => entry.order_id !== order.id)
  const history = invalidTimeline ? undefined : timeline
  const chooseAction = () => {
    setError('')
    if (action) {
      // Formal delivery stays on its confirmation page, never a direct status PATCH.
      if (action.action === 'upload_delivery') navigate(withBusinessReturn(`/orders/${order.id}/delivery`, source))
      else statusMutation.mutate({ status: action.status, action: action.action })
    } else if (hasNavigationAction) navigate(withBusinessReturn(navigationAction.to, source))
  }
  return <Layout title="LensFlow"><div className="workspace-redesign-page order-detail-workspace">
    <WorkspaceHeader title={`订单 #${order.id}`}
      meta={<><span>预约 #{order.booking_id}</span><span>创建于 {workspaceDate(order.created_at)}</span></>}
      actions={<Button type="button" density="compact" variant="plain" onClick={() => navigate(returnTo)}>← {businessReturnLabel(returnTo)}</Button>} />
    <section className="order-current-stage" aria-label="当前工作阶段">
      <div><h2>{workflow.stage}</h2><p>{workflow.description}</p></div>
      {stageActionAllowed && (action || hasNavigationAction) && <div className="order-stage-action"><Button type="button" density="compact" variant="tinted" effect="glass"
        disabled={statusMutation.isPending} loading={statusMutation.isPending} onClick={chooseAction}>{action?.label ?? navigationAction.label}</Button></div>}
    </section>
    {error && <p role="alert" className="order-transition-error">{error}</p>}
    {canPhotoWrite && <OrderWorkflowNavigation orderId={order.id} status={order.status} source={source} />}
    {order.company_id === null && <p className="text-label-muted">本人历史订单按原有明确归属核验，不代表公司全局操作权限。</p>}
    {!canPhotoWrite && <p className="text-label-muted">{canWrite ? '当前保留公司业务管理权限；编辑与上传需要另行开启摄影师身份。' : '当前成员为只读权限，编辑与上传需要摄影师身份及订单授权。'}</p>}
    <OrderPhotoManager key={order.id} orderId={order.id} status={order.status} navigation="workflow" readOnly={!canPhotoWrite} />
    {canPhotoWrite && order.status === 'WAITING_REVIEW' && <ListGroup header="选片"><ListItem title="准备选片集" onClick={() => navigate(`/orders/${order.id}/selection`)} showChevron isLast /></ListGroup>}
    {['WAITING_SELECTION', 'WAITING_RETOUCH', 'RETOUCHING', 'WAITING_CLIENT_CONFIRM'].includes(order.status) && <ListGroup header="选片"><ListItem title="查看客户选片状态" onClick={() => navigate(`/orders/${order.id}/selection`)} showChevron isLast /></ListGroup>}
    <section className="order-history" aria-label="订单操作记录">
      {timelineLoading && <p role="status" className="order-history-loading"><Spinner decorative size="sm" />正在加载操作记录</p>}
      {timelineError && <ErrorState title="操作记录加载失败" onRetry={() => { void refetchTimeline() }} />}
      {invalidTimeline && <p role="alert">操作记录与当前订单不匹配</p>}
      {history && <details><summary>操作记录 <span>{history.length ? `${history.length} 条` : '暂无记录'}</span></summary>
        {history.length > 0 ? <ol>{history.map(entry => <HistoryEntry key={entry.id} entry={entry} />)}</ol> : <p className="order-history-empty">暂无操作记录</p>}
      </details>}
    </section>
  </div></Layout>
}
function OrderWorkflowNavigation({ orderId, status, source }: { orderId: number; status: OrderStatus; source: string }) {
  const stage = ['CONFIRMED', 'WAITING_SHOOT', 'WAITING_UPLOAD', 'PENDING_CONFIRM'].includes(status) ? 0
    : ['ANALYZING', 'WAITING_REVIEW', 'WAITING_SELECTION'].includes(status) ? 1
      : ['WAITING_RETOUCH', 'RETOUCHING', 'WAITING_CLIENT_CONFIRM'].includes(status) ? 2
        : ['WAITING_DELIVERY', 'DELIVERED', 'ARCHIVED'].includes(status) ? 4 : -1
  const deliveryAvailable = ['WAITING_DELIVERY', 'DELIVERED', 'ARCHIVED'].includes(status)
  return <nav className="order-workflow-nav" aria-label="订单工作流程"><ol>
    <li data-current={stage === 0}><span aria-hidden="true">01</span><a href="#order-photos" aria-current={stage === 0 ? 'step' : undefined}>照片与上传</a><small>原图与订单图库</small></li>
    <li data-current={stage === 1}><span aria-hidden="true">02</span><Link to={withBusinessReturn(`/orders/${orderId}/analysis`, source)} aria-current={stage === 1 ? 'step' : undefined}>分析复核</Link><Link className="order-workflow-secondary" to={`/orders/${orderId}/library`}>筛选与标记 →</Link></li>
    <li data-current={stage === 2}><span aria-hidden="true">03</span><Link to={withBusinessReturn(`/orders/${orderId}/retouch`, source)} aria-current={stage === 2 ? 'step' : undefined}>修图协作</Link><small>选片后的任务与反馈</small></li>
    <li><span aria-hidden="true">04</span><Link to={withBusinessReturn(`/orders/${orderId}/delivery-library`, source)}>成品库</Link><small>已保存的私有版本</small></li>
    <li data-current={stage === 4}><span aria-hidden="true">05</span>{deliveryAvailable ? <Link to={withBusinessReturn(`/orders/${orderId}/delivery`, source)} aria-current={stage === 4 ? 'step' : undefined}>正式交付</Link> : <span className="order-workflow-unavailable">正式交付</span>}<small>{deliveryAvailable ? '检查并确认交付客户' : '等待订单进入交付阶段'}</small></li>
  </ol></nav>
}
function HistoryEntry({ entry }: { entry: OrderTimeline }) {
  const label = HISTORY_LABELS[entry.action] ?? `${STATUS_LABELS[entry.to_status] ?? entry.to_status}记录`
  return <li><div><strong title={entry.action}>{label}</strong><p>{entry.from_status ? `${STATUS_LABELS[entry.from_status] ?? entry.from_status} → ` : ''}{STATUS_LABELS[entry.to_status] ?? entry.to_status}</p>{entry.note && <p>{entry.note}</p>}</div><time dateTime={entry.created_at} title={new Date(entry.created_at).toLocaleString()}>{workspaceDate(entry.created_at)}</time></li>
}
