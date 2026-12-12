import { act, render } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { expect, it, vi } from 'vitest'
import { AuthQueryBoundary } from './AuthQueryBoundary'
import { useAuthStore } from '@/stores/auth'

it('drops all private cached responses on logout or account replacement', () => {
  const client = new QueryClient()
  const account = { id: 1, email: null, name: 'C', role: 'client' as const, created_at: '' }
  useAuthStore.getState().setSession(account, 'first')
  render(<QueryClientProvider client={client}><AuthQueryBoundary /></QueryClientProvider>)
  client.setQueryData(['orders'], ['private first account'])
  act(() => useAuthStore.getState().setSession({ ...account, id: 2 }, 'second'))
  expect(client.getQueryData(['orders'])).toBeUndefined()
  client.setQueryData(['deliveries'], ['private second account'])
  act(() => useAuthStore.getState().logout())
  expect(client.getQueryData(['deliveries'])).toBeUndefined()
})

it('clears a locally expired JWT and private cache without treating decoded claims as authorization', () => {
  vi.useFakeTimers()
  try {
    const client = new QueryClient()
    const account = { id: 1, email: null, name: 'C', role: 'client' as const, created_at: '' }
    const token = `header.${btoa(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 2 }))}.signature`
    useAuthStore.getState().setSession(account, token)
    render(<QueryClientProvider client={client}><AuthQueryBoundary /></QueryClientProvider>)
    client.setQueryData(['private'], 'sensitive')
    act(() => vi.advanceTimersByTime(2100))
    expect(useAuthStore.getState().token).toBeNull()
    expect(client.getQueryData(['private'])).toBeUndefined()
  } finally { vi.useRealTimers() }
})

it('invalidates private caches and verification after a session changes in another tab', () => {
  const client = new QueryClient()
  const account = { id: 1, email: null, name: 'C', role: 'client' as const, created_at: '' }
  useAuthStore.getState().setSession(account, 'first')
  render(<QueryClientProvider client={client}><AuthQueryBoundary /></QueryClientProvider>)
  client.setQueryData(['private'], 'old account')
  act(() => {
    localStorage.setItem('access_token', 'from-other-tab')
    window.dispatchEvent(new StorageEvent('storage', { key: 'access_token', newValue: 'from-other-tab' }))
  })
  expect(client.getQueryData(['private'])).toBeUndefined()
  expect(useAuthStore.getState().verifiedToken).toBeNull()
  expect(useAuthStore.getState().token).toBe('from-other-tab')
  act(() => {
    localStorage.removeItem('access_token')
    window.dispatchEvent(new StorageEvent('storage', { key: 'access_token', newValue: null }))
  })
  expect(useAuthStore.getState().token).toBeNull()
})
