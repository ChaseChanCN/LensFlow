import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { getBusinessSession, type BusinessSession } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
import { useBusinessSession } from './useBusinessSession'

vi.mock('@/api/business', async importOriginal => ({ ...await importOriginal<typeof import('@/api/business')>(), getBusinessSession: vi.fn() }))
const session: BusinessSession = { user: { id: 8, name: '成员', role: 'photographer', email: null, created_at: '' },
  company: { id: 3, name: '公司', description: null, contact_phone: null, status: 'approved', founder_user_id: 7, reviewed_at: null, reviewed_by: null, review_reason: null, created_at: '', updated_at: '' },
  membership: { id: 8, user_id: 8, company_id: 3, name: '成员', role: 'photographer', status: 'active', is_bookable: false, created_at: '', approved_at: null }, legacy_access_available: true }
beforeEach(() => { vi.clearAllMocks(); useAuthStore.getState().setSession(session.user, 'test-session') })
function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } })
  client.setQueryData(['business-session', 8, 'test-session'], session)
  client.setQueryData(['orders', 8], [{ id: 17, company_id: 3 }])
  client.setQueryData(['public-companies', ''], [{ id: 3 }])
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
  return { client, ...renderHook(() => ({ ...useBusinessSession() }), { wrapper }) }
}
it.each([
  ['member role', { ...session, membership: { ...session.membership!, role: 'staff' as const } }],
  ['photographer capability', { ...session, membership: { ...session.membership!, is_photographer: true } }],
  ['bookability', { ...session, membership: { ...session.membership!, is_bookable: true } }],
  ['member status', { ...session, membership: { ...session.membership!, status: 'disabled' as const } }],
  ['company status', { ...session, company: { ...session.company!, status: 'suspended' as const } }],
  ['company identity', { ...session, company: { ...session.company!, id: 9 }, membership: { ...session.membership!, company_id: 9 } }],
])('drops cached private business data when the same token changes %s', async (_label, next) => {
  vi.mocked(getBusinessSession).mockResolvedValue(next)
  const { client, result } = setup()
  await act(async () => { await result.current.refetch() })
  await waitFor(() => expect(result.current.data).toEqual(next))
  expect(client.getQueryData(['orders', 8])).toBeUndefined()
  expect(client.getQueryData(['public-companies', ''])).toEqual([{ id: 3 }])
  expect(client.getQueryData(['business-session', 8, 'test-session'])).toEqual(next)
})
it('keeps existing private data when the scope is unchanged', async () => {
  vi.mocked(getBusinessSession).mockResolvedValue({ ...session, company: { ...session.company!, name: '更新名称' } })
  const { client, result } = setup()
  await act(async () => { await result.current.refetch() })
  expect(client.getQueryData(['orders', 8])).toEqual([{ id: 17, company_id: 3 }])
})
it('adopts the authoritative same-user business role after company application', async () => {
  useAuthStore.getState().setSession({ ...session.user, role: 'client' }, 'test-session')
  vi.mocked(getBusinessSession).mockResolvedValue(session)
  const { result } = setup()
  await act(async () => { await result.current.refetch() })
  await waitFor(() => expect(useAuthStore.getState().user?.role).toBe('photographer'))
  expect(useAuthStore.getState().user?.id).toBe(session.user.id)
  expect(useAuthStore.getState().token).toBe('test-session')
})




