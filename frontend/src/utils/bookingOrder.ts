import type { Booking } from '@/api/bookings'
import type { Order } from '@/api/orders'

/** GET /orders already applies server authorization. Never derive an Order ID from a Booking ID. */
export function bookingOrderResult(booking: Booking, orders: Order[]):
  { state: 'ready'; order: Order } | { state: 'missing' | 'ambiguous' | 'error' } {
  if (!Array.isArray(orders) || orders.some(order => !order || typeof order !== 'object')) return { state: 'error' }
  const matches = orders.filter(order => order.booking_id === booking.id)
  if (!matches.length) return { state: 'missing' }
  if (matches.length !== 1) return { state: 'ambiguous' }
  const order = matches[0]
  if (!Number.isSafeInteger(order.id) || order.id <= 0 || order.client_id !== booking.client_id || order.company_id !== booking.company_id || order.photographer_id !== booking.photographer_id) return { state: 'error' }
  return { state: 'ready', order }
}
