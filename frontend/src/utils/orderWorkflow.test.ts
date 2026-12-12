import { expect, it } from 'vitest'
import type { OrderStatus } from '@/types'
import { orderActivityTime, workflowFor } from './orderWorkflow'

it.each([
  ['PENDING_CONFIRM', '/bookings/71', true, 'preparation'],
  ['CONFIRMED', '/orders/37', true, 'preparation'],
  ['WAITING_SHOOT', '/orders/37', true, 'preparation'],
  ['WAITING_UPLOAD', '/orders/37/upload', true, 'processing'],
  ['ANALYZING', '/orders/37/analysis', true, 'processing'],
  ['WAITING_REVIEW', '/orders/37/analysis', true, 'processing'],
  ['WAITING_SELECTION', '/orders/37', true, 'processing'],
  ['WAITING_RETOUCH', '/orders/37/retouch', true, 'processing'],
  ['RETOUCHING', '/orders/37/retouch', true, 'processing'],
  ['WAITING_CLIENT_CONFIRM', '/orders/37/retouch', true, 'processing'],
  ['WAITING_DELIVERY', '/orders/37/delivery', true, 'delivery'],
  ['DELIVERED', '/orders/37/delivery', false, 'finished'],
  ['ARCHIVED', '/orders/37', false, 'finished'],
  ['CANCELLED', '/orders/37', false, 'finished'],
] as const)('offers safe navigation for %s without treating saved files as a delivery', (status, to, active, group) => {
  const workflow = workflowFor({ id: 37, booking_id: 71, status })
  expect(workflow.action.to).toBe(to)
  expect(workflow.active).toBe(active)
  expect(workflow.group).toBe(group)
  expect(workflow.stage).not.toBe(status)
  expect(workflow.description).not.toBe('')
})
it('falls back safely for an unrecognized stage and never guesses a photo id', () => {
  expect(workflowFor({ id: 93, booking_id: 1, status: 'NEW_STAGE' as OrderStatus }).action).toEqual({ label: '查看订单', to: '/orders/93' })
  expect(workflowFor({ id: 93, booking_id: 1, status: 'RETOUCHING' }).action.to).not.toContain('/photos/')
})
it('sorts recent work by actual update time and handles missing/invalid timestamps', () => {
  expect(orderActivityTime({ updated_at: '2026-10-30T00:00:00Z', created_at: '2026-01-01T00:00:00Z' })).toBe(Date.parse('2026-10-30T00:00:00Z'))
  expect(orderActivityTime({ updated_at: '', created_at: '2026-01-01T00:00:00Z' })).toBe(Date.parse('2026-01-01T00:00:00Z'))
  expect(orderActivityTime({ updated_at: 'bad', created_at: 'bad' })).toBe(0)
})
