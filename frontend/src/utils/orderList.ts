import type { Order } from '@/api/orders'
import { orderActivityTime, workflowFor } from './orderWorkflow'

export const orderListSorts = ['updated', 'created', 'id_desc', 'id_asc'] as const
export type OrderListSort = typeof orderListSorts[number]
export function filterOrderList(orders: readonly Order[], stage: string, search: string, sort: OrderListSort) {
  const term = search.trim().toLocaleLowerCase()
  return orders.filter(order => {
    const flow = workflowFor(order)
    const matchesStage = stage === 'all' || (stage === 'active' ? flow.active : stage === 'delivery' ? flow.group === 'delivery' : !flow.active)
    return matchesStage && (!term || [String(order.id), `#${order.id}`, String(order.booking_id), String(order.photographer_id)].some(value => value.toLocaleLowerCase().includes(term)))
  }).sort((a, b) => sort === 'id_asc' ? a.id - b.id : sort === 'id_desc' ? b.id - a.id : sort === 'created'
    ? (Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0) || b.id - a.id
    : orderActivityTime(b) - orderActivityTime(a) || b.id - a.id)
}
