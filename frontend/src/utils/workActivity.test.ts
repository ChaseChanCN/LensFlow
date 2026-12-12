import { describe, it, expect } from 'vitest'
import type { Order, OrderTimeline } from '@/api/orders'
import type { DashboardScope } from './dashboardTasks'
import { activityDate, activityCalendar, activityOrders, aggregateActivity } from './workActivity'
const scope: DashboardScope = { userId: 7, companyId: 3, role: 'company_admin', key: 'test' }
const order = (id: number, company_id: number | null, photographer_id = 7) => ({ id, company_id, photographer_id, updated_at: '2026-11-07' } as Order)
const event = (id: number, overrides: Partial<OrderTimeline> = {}) => ({ id, order_id: 1, actor_id: 7, action: 'upload', created_at: '2026-11-06T16:00:00', ...overrides } as OrderTimeline)
describe('real activity scope and dates', () => {
  it('buckets naive backend UTC and offset timestamps into Shanghai calendar dates', () => {
    expect(activityDate('2026-11-06T16:00:00')).toBe('2026-11-07')
    expect(activityDate('2026-11-07T01:00:00+09:00')).toBe('2026-11-07')
    expect(activityDate('bad-date')).toBeNull()
  })
  it('isolates companies and personal history, and restricts company aggregation by role', () => {
    const orders = [order(1, 3), order(2, 3, 8), order(3, 4), order(4, null), order(5, null, 8), order(1, 3)]
    expect(activityOrders(orders, scope, 'mine').map(o => o.id).sort()).toEqual([1, 4])
    expect(activityOrders(orders, scope, 'company').map(o => o.id).sort()).toEqual([1, 2])
    expect(activityOrders(orders, { ...scope, role: 'photographer' }, 'company')).toEqual([])
  })
  it('counts recorded events once, excludes mismatched orders, invalid dates and other actors', () => {
    const records = [{ orderId: 1, events: [event(1), event(1), event(2, { actor_id: 8 }), event(3, { order_id: 9 }), event(4, { created_at: 'bad' })] }]
    const mine = aggregateActivity(records, scope, 'mine', '2025-11-08', '2026-11-07')
    expect(mine.total).toBe(1); expect(mine.invalid).toBe(2); expect(mine.days.get('2026-11-07')?.types).toEqual({ upload: 1 })
    expect(aggregateActivity(records, scope, 'company', '2025-11-08', '2026-11-07').total).toBe(2)
  })
  it('renders 365 natural dates aligned to full Sunday weeks without future activity', () => {
    const calendar = activityCalendar(new Date('2026-11-07T20:00:00Z'))
    expect(calendar.end).toBe('2026-11-08'); expect(calendar.days.filter(d => d.included)).toHaveLength(365)
    expect(calendar.days.length % 7).toBe(0); expect(new Date(calendar.days[0].date).getUTCDay()).toBe(0)
  })
})

it.each([90,365] as const)('keeps %s inclusive natural dates inside complete Sunday weeks',range=>{
  const now=new Date('2026-11-07T20:00:00Z'),calendar=activityCalendar(now,range)
  const dates=calendar.days.filter(d=>d.included)
  expect(dates).toHaveLength(range)
  expect(dates[0].date).toBe(calendar.start)
  expect(dates.at(-1)?.date).toBe('2026-11-08')
  expect(calendar.days.length%7).toBe(0)
  expect(new Date(calendar.days[0].date).getUTCDay()).toBe(0)
  const records=[{orderId:1,events:[event(1,{created_at:calendar.start+'T00:00:00+08:00'}),event(2,{created_at:'2026-11-08T23:00:00+08:00'}),event(3,{created_at:'2026-11-09T00:00:00+08:00'}),event(4,{created_at:new Date(Date.parse(calendar.start+'T00:00:00Z')-86400000).toISOString()})]}]
  expect(aggregateActivity(records,scope,'mine',calendar.start,calendar.end).total).toBe(2)
})
