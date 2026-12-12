import { describe, expect, it } from 'vitest'
import type { Booking } from '@/api/bookings'
import type { Order } from '@/api/orders'
import { bookingOrderResult } from './bookingOrder'

const booking: Booking = { id: 12, company_id: 3, client_id: 5, photographer_id: 18, shoot_type: 'portrait', preferred_date: null, contact_info: 'test', note: null, location: null, duration_hours: null, status: 'confirmed', created_at: '', updated_at: '' }
const order: Order = { id: 87, booking_id: 12, company_id: 3, client_id: 5, photographer_id: 18, status: 'CONFIRMED', created_at: '', updated_at: '', archived_at: null }

describe('authoritative Booking to Order lookup', () => {
  it('uses the distinct server Order ID and ignores unrelated authorized orders', () => {
    expect(bookingOrderResult(booking, [{ ...order, id: 12, booking_id: 21 }, order])).toEqual({ state: 'ready', order })
  })
  it('reports missing instead of guessing an Order ID from the Booking ID', () => {
    expect(bookingOrderResult(booking, [])).toEqual({ state: 'missing' })
    expect(bookingOrderResult(booking, [{ ...order, id: booking.id, booking_id: 21 }])).toEqual({ state: 'missing' })
  })
  it('rejects multiple matches instead of taking the first Order', () => {
    expect(bookingOrderResult(booking, [order, { ...order, id: 88 }])).toEqual({ state: 'ambiguous' })
  })
  it.each([
    { name: 'company', value: { ...order, company_id: 99 } },
    { name: 'client', value: { ...order, client_id: 99 } },
    { name: 'photographer', value: { ...order, photographer_id: 99 } },
    { name: 'invalid ID', value: { ...order, id: 0 } },
    { name: 'unsafe ID', value: { ...order, id: Number.MAX_SAFE_INTEGER + 1 } },
    { name: 'missing company', value: { ...order, company_id: undefined } },
  ])('rejects an Order whose $name cannot be matched to Booking ownership', ({ value }) => {
    expect(bookingOrderResult(booking, [value])).toEqual({ state: 'error' })
  })
  it('keeps explicit historical NULL-company ownership without inventing a company', () => {
    const historical = { ...booking, company_id: null }
    const owned = { ...order, company_id: null }
    expect(bookingOrderResult(historical, [owned])).toEqual({ state: 'ready', order: owned })
    expect(bookingOrderResult(historical, [order])).toEqual({ state: 'error' })
  })
  it('rejects malformed server collections rather than exposing an unsafe link', () => {
    expect(bookingOrderResult(booking, null as unknown as Order[])).toEqual({ state: 'error' })
    expect(bookingOrderResult(booking, [null] as unknown as Order[])).toEqual({ state: 'error' })
  })
})
