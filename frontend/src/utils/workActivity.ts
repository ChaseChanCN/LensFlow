import type { Order, OrderTimeline } from '@/api/orders'
import type { DashboardScope } from './dashboardTasks'

export type ActivityView = 'mine' | 'company'
export const ACTIVITY_LIMIT = 30
const dayMs = 86400000
const businessDate = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' })
export function activityDate(value: string | Date): string | null {
  const date = value instanceof Date ? value : new Date(/(?:Z|[+-][0-9]{2}:[0-9]{2})$/i.test(value) ? value : value + 'Z')
  if (!Number.isFinite(date.getTime())) return null
  return businessDate.format(date)
}
export function activityOrders(orders: readonly Order[], scope: DashboardScope, view: ActivityView) {
  const unique = new Map<number, Order>()
  for (const order of orders) {
    const company = scope.companyId !== null && order.company_id === scope.companyId
    const own = order.photographer_id === scope.userId
    const allowed = view === 'company'
      ? company && (scope.role === 'company_admin' || scope.role === 'staff')
      : own && (company || order.company_id === null)
    if (allowed) {
      const prior = unique.get(order.id)
      if (!prior || order.updated_at > prior.updated_at) unique.set(order.id, order)
    }
  }
  return [...unique.values()].sort((a, b) => b.updated_at.localeCompare(a.updated_at) || b.id - a.id)
}
export function activityCalendar(now = new Date(), rangeDays: 90 | 365 = 365) {
  const today = activityDate(now)!
  const end = Date.parse(today + 'T00:00:00Z')
  const start = end - (rangeDays - 1) * dayMs
  const gridStart = start - new Date(start).getUTCDay() * dayMs
  const days = Array.from({ length: Math.ceil((end - gridStart + dayMs) / (7 * dayMs)) * 7 }, (_, index) => {
    const time = gridStart + index * dayMs
    return { date: new Date(time).toISOString().slice(0, 10), included: time >= start && time <= end }
  })
  return { days, start: new Date(start).toISOString().slice(0, 10), end: today }
}
export interface ActivityDay { total: number; types: Record<string, number> }
export function aggregateActivity(records: { orderId: number; events: OrderTimeline[] }[], scope: DashboardScope, view: ActivityView, start: string, end: string) {
  const days = new Map<string, ActivityDay>(), seen = new Set<number>()
  let invalid = 0
  for (const record of records) for (const event of record.events) {
    if (!event || event.order_id !== record.orderId || !Number.isSafeInteger(event.id) || !event.action || !activityDate(event.created_at)) { invalid++; continue }
    if (seen.has(event.id)) continue
    seen.add(event.id)
    if (view === 'mine' && event.actor_id !== scope.userId) continue
    const date = activityDate(event.created_at)!
    if (date < start || date > end) continue
    const day = days.get(date) ?? { total: 0, types: Object.create(null) as Record<string, number> }
    day.total++; day.types[event.action] = (day.types[event.action] ?? 0) + 1; days.set(date, day)
  }
  return { days, invalid, total: [...days.values()].reduce((sum, day) => sum + day.total, 0) }
}
export function activityIntensity(count: number) { return count === 0 ? 0 : count <= 1 ? 1 : count <= 3 ? 2 : count <= 6 ? 3 : 4 }
