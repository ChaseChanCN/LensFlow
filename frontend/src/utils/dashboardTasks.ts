import type { Booking } from '@/api/bookings'
import type { BusinessSession, MemberRole } from '@/api/business'
import type { Order } from '@/api/orders'
import { orderActivityTime, workflowFor } from './orderWorkflow'

export interface DashboardScope {
  userId: number
  companyId: number | null
  role: MemberRole | 'legacy'
  key: string
}

export interface DashboardTask {
  order: Order
  source: 'company' | 'legacy'
  stage: string
  description: string
  action: { label: string; to: string }
}

/** UI scope only. The API remains responsible for authoritative object authorization. */
export function dashboardScope(session: BusinessSession | undefined, userId: number | undefined): DashboardScope | null {
  if (!session || session.user?.id !== userId || session.user?.role !== 'photographer') return null
  const member = session.membership
  const company = session.company
  if (company?.status === 'approved' && member?.status === 'active'
    && member.user_id === userId && member.company_id === company.id
    && ['company_admin', 'photographer', 'staff'].includes(member.role)) {
    return { userId, companyId: company.id, role: member.role, key: `${userId}:${company.id}:${member.id}:${member.role}` }
  }
  return session.legacy_access_available
    ? { userId: session.user.id, companyId: null, role: 'legacy', key: `${userId}:legacy` }
    : null
}

function ownsLegacy(record: { company_id?: number | null; photographer_id: number | null }, scope: DashboardScope) {
  return record.company_id === null && record.photographer_id === scope.userId
}

function visibleOrder(order: Order, scope: DashboardScope) {
  if (ownsLegacy(order, scope)) return true
  return scope.companyId !== null && order.company_id === scope.companyId
    && (scope.role === 'company_admin' || scope.role === 'staff' || order.photographer_id === scope.userId)
}

const actionable: Record<string, { rank: number; label: string; suffix: string }> = {
  WAITING_DELIVERY: { rank: 0, label: '准备正式交付', suffix: '/delivery' },
  WAITING_UPLOAD: { rank: 1, label: '上传照片', suffix: '/upload' },
  WAITING_REVIEW: { rank: 1, label: '复核照片', suffix: '/analysis' },
  WAITING_RETOUCH: { rank: 2, label: '查看修图任务', suffix: '/retouch' },
  RETOUCHING: { rank: 2, label: '继续修图协作', suffix: '/retouch' },
}

/** One latest record per ID; completed records never become outstanding work. */
export function classifyDashboardOrders(orders: readonly Order[], scope: DashboardScope) {
  const unique = new Map<number, Order>()
  for (const order of orders) {
    if (!visibleOrder(order, scope)) continue
    const prior = unique.get(order.id)
    if (!prior || orderActivityTime(order) > orderActivityTime(prior)) unique.set(order.id, order)
  }
  const action: DashboardTask[] = []
  const waiting: DashboardTask[] = []
  for (const order of unique.values()) {
    const workflow = workflowFor(order)
    if (!workflow.active) continue
    const next = scope.role === 'staff' ? undefined : actionable[order.status]
    const task: DashboardTask = {
      order, source: order.company_id === null ? 'legacy' : 'company', stage: workflow.stage,
      description: next ? workflow.description : scope.role === 'staff' ? `当前阶段：${workflow.stage}，可查看订单与照片。` : workflow.description,
      action: next ? { label: next.label, to: `/orders/${order.id}${next.suffix}` }
        : { label: scope.role === 'staff' ? '查看订单' : '查看进度', to: `/orders/${order.id}` },
    }
    ;(next ? action : waiting).push(task)
  }
  const recentFirst = (a: DashboardTask, b: DashboardTask) => orderActivityTime(b.order) - orderActivityTime(a.order) || b.order.id - a.order.id
  action.sort((a, b) => actionable[a.order.status].rank - actionable[b.order.status].rank || recentFirst(a, b))
  waiting.sort(recentFirst)
  return { action, waiting }
}

export function pendingDashboardBookings(bookings: readonly Booking[], scope: DashboardScope): Booking[] {
  const unique = new Map<number, Booking>()
  for (const booking of bookings) {
    const companyVisible = scope.companyId !== null && booking.company_id === scope.companyId
      && (scope.role === 'company_admin' || scope.role === 'staff' || booking.photographer_id === scope.userId || booking.photographer_id === null)
    if (!companyVisible && !ownsLegacy(booking, scope)) continue
    const prior = unique.get(booking.id)
    if (!prior || orderActivityTime(booking) > orderActivityTime(prior)) unique.set(booking.id, booking)
  }
  return [...unique.values()].filter(booking => booking.status === 'pending')
    .sort((a, b) => (Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0) || b.id - a.id)
}

/** Date-only booking values are business dates, never converted through a timezone. */
export function dashboardBookingDate(value: string | null): string {
  if (!value) return '拍摄日期待定'
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  if (dateOnly) return `拍摄日期 ${Number(dateOnly[2])}月${Number(dateOnly[3])}日`
  const date = new Date(value)
  return Number.isFinite(date.getTime()) ? `拍摄时间 ${date.toLocaleString('zh-CN')}` : '拍摄时间未记录'
}
