import { describe, expect, it } from 'vitest'
import type { BusinessSession, MemberRole } from '@/api/business'
import type { Booking } from '@/api/bookings'
import type { Order } from '@/api/orders'
import { classifyDashboardOrders, dashboardBookingDate, dashboardScope, pendingDashboardBookings } from './dashboardTasks'

function session(role: MemberRole = 'photographer'): BusinessSession {
  return {
    user: { id: 7, role: 'photographer', name: '摄影师', email: null, created_at: '' },
    company: { id: 3, name: '工作室', status: 'approved', description: null, contact_phone: null, founder_user_id: 7, reviewed_by: 1, reviewed_at: '', review_reason: null, created_at: '', updated_at: '' },
    membership: { id: 11, company_id: 3, user_id: 7, role, status: 'active', is_bookable: true, name: '摄影师', created_at: '', approved_at: '' },
    legacy_access_available: true,
  }
}
function order(id: number, status: Order['status'] = 'WAITING_UPLOAD', overrides: Partial<Order> = {}): Order {
  return { id, status, booking_id: id + 100, company_id: 3, client_id: 2, photographer_id: 7, created_at: '2026-11-01T00:00:00Z', updated_at: '2026-11-02T00:00:00Z', archived_at: null, ...overrides }
}
function booking(id: number, overrides: Partial<Booking> = {}): Booking {
  return { id, company_id: 3, client_id: 2, photographer_id: null, shoot_type: '人像', preferred_date: null, contact_info: '', note: null, location: null, duration_hours: null, status: 'pending', created_at: '2026-11-01T00:00:00Z', updated_at: '2026-11-01T00:00:00Z', ...overrides }
}

describe('dashboard task scope and classification', () => {
  it('keeps company administrator work and explicit own legacy separate from foreign work', () => {
    const scope = dashboardScope(session('company_admin'), 7)!
    const tasks = classifyDashboardOrders([
      order(1, 'WAITING_UPLOAD', { photographer_id: 8 }), order(2, 'WAITING_UPLOAD', { company_id: null }),
      order(3, 'WAITING_UPLOAD', { company_id: 4 }), order(4, 'WAITING_UPLOAD', { company_id: null, photographer_id: 8 }),
    ], scope)
    expect(tasks.action.map(task => [task.order.id, task.source])).toEqual([[2, 'legacy'], [1, 'company']])
  })

  it('shows only assigned photographer orders, their bookings and unassigned pending bookings', () => {
    const scope = dashboardScope(session(), 7)!
    expect(classifyDashboardOrders([order(1), order(2, 'WAITING_UPLOAD', { photographer_id: 8 })], scope).action.map(task => task.order.id)).toEqual([1])
    expect(pendingDashboardBookings([
      booking(1), booking(2, { photographer_id: 7 }), booking(3, { photographer_id: 8 }),
      booking(4, { company_id: 4 }), booking(5, { status: 'confirmed' }),
    ], scope).map(item => item.id)).toEqual([2, 1])
  })

  it('deduplicates by the latest state, separates action from waiting, and excludes finished work', () => {
    const tasks = classifyDashboardOrders([
      order(1, 'WAITING_UPLOAD'), order(1, 'WAITING_SELECTION', { updated_at: '2026-11-03T00:00:00Z' }),
      order(2, 'WAITING_DELIVERY', { updated_at: '2026-10-20T00:00:00Z' }), order(3, 'WAITING_UPLOAD'),
      order(4, 'WAITING_REVIEW', { updated_at: '2026-11-03T00:00:00Z' }), order(5, 'RETOUCHING'),
      order(6, 'DELIVERED'), order(7, 'ARCHIVED'), order(8, 'CANCELLED'),
    ], dashboardScope(session(), 7)!)
    expect(tasks.action.map(task => task.order.id)).toEqual([2, 4, 3, 5])
    expect(tasks.waiting.map(task => task.order.id)).toEqual([1])
    expect(new Set([...tasks.action, ...tasks.waiting].map(task => task.order.id)).size).toBe(5)
  })

  it('keeps all staff rows read only, including their explicit historical orders', () => {
    const tasks = classifyDashboardOrders([order(1), order(2, 'WAITING_DELIVERY'), order(3, 'RETOUCHING', { company_id: null })], dashboardScope(session('staff'), 7)!)
    expect(tasks.action).toEqual([])
    expect(tasks.waiting).toHaveLength(3)
    expect(tasks.waiting.every(task => task.action.label === '查看订单' && task.action.to === `/orders/${task.order.id}`)).toBe(true)
  })

  it('uses legacy as an explicit object scope and rejects mismatched or nonbusiness identity', () => {
    const suspended = session()
    suspended.company!.status = 'suspended'
    const scope = dashboardScope(suspended, 7)!
    expect(scope.role).toBe('legacy')
    expect(classifyDashboardOrders([order(1), order(2, 'WAITING_UPLOAD', { company_id: null }), order(3, 'WAITING_UPLOAD', { company_id: undefined })], scope).action.map(task => task.order.id)).toEqual([2])
    expect(dashboardScope(suspended, 8)).toBeNull()
    expect(dashboardScope({ ...suspended, legacy_access_available: false }, 7)).toBeNull()
    expect(dashboardScope({ ...suspended, user: { ...suspended.user, role: 'admin' } }, 7)).toBeNull()
  })

  it('never turns waiting customers, analysis or unknown statuses into a write action', () => {
    const statuses = ['ANALYZING', 'WAITING_SELECTION', 'WAITING_CLIENT_CONFIRM', 'FUTURE_STATUS'] as Order['status'][]
    const tasks = classifyDashboardOrders(statuses.map((status, id) => order(id + 1, status)), dashboardScope(session(), 7)!)
    expect(tasks.action).toHaveLength(0)
    expect(tasks.waiting.every(task => task.action.to === `/orders/${task.order.id}`)).toBe(true)
  })

  it('keeps date-only booking dates in their business day and does not invent missing dates', () => {
    expect(dashboardBookingDate('2026-11-03')).toBe('拍摄日期 11月3日')
    expect(dashboardBookingDate(null)).toBe('拍摄日期待定')
    expect(dashboardBookingDate('unrecorded')).toBe('拍摄时间未记录')
  })
})
