import { expect, it } from 'vitest'
import { filterOrderList } from './orderList'
import type { Order } from '@/api/orders'
const rows: Order[] = [
  { id: 4, booking_id: 18, photographer_id: 7, company_id: 3, client_id: 2, status: 'WAITING_UPLOAD', created_at: '2026-01-01', updated_at: '2026-02-03', archived_at: null },
  { id: 5, booking_id: 19, photographer_id: 8, company_id: 3, client_id: 2, status: 'WAITING_SELECTION', created_at: '2026-01-02', updated_at: '2026-02-01', archived_at: null },
  { id: 6, booking_id: 20, photographer_id: 7, company_id: 3, client_id: 2, status: 'DELIVERED', created_at: '2026-01-03', updated_at: '2026-02-02', archived_at: null },
]
it('intersects authorized identifier search with a real business stage', () => {
  expect(filterOrderList(rows,'active','7','updated').map(r=>r.id)).toEqual([4])
  expect(filterOrderList(rows,'all','19','updated').map(r=>r.id)).toEqual([5])
  expect(filterOrderList(rows,'finished','', 'updated').map(r=>r.id)).toEqual([6])
})
it('sorts copies with deterministic identity ties without mutating the API response', () => {
  expect(filterOrderList(rows,'all','','updated').map(r=>r.id)).toEqual([4,6,5])
  expect(filterOrderList(rows,'all','','created').map(r=>r.id)).toEqual([6,5,4])
  expect(filterOrderList(rows,'all','','id_asc').map(r=>r.id)).toEqual([4,5,6])
  expect(rows.map(r=>r.id)).toEqual([4,5,6])
})
it('does not search fabricated client names or infer fields absent from the response', () => {
  expect(filterOrderList(rows,'all','Imaginary Client','updated')).toEqual([])
})
