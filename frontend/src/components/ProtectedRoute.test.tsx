import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { getMe } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
vi.mock('@/api/auth', () => ({ getMe: vi.fn() }))
const user = { id: 1, email: null, name: 'Current', role: 'client' as const, created_at: '' }
beforeEach(() => { vi.resetAllMocks(); localStorage.clear(); useAuthStore.getState().logout() })
function show() {
  return render(<MemoryRouter initialEntries={['/protected']}><Routes><Route path="/login" element={<div>Login Page</div>} /><Route path="/protected" element={<ProtectedRoute><div>Protected Content</div></ProtectedRoute>} /></Routes></MemoryRouter>)
}
describe('ProtectedRoute server-authoritative restoration', () => {
  it('redirects unauthenticated users without loading protected children', () => {
    show(); expect(screen.getByText('Login Page')).toBeInTheDocument(); expect(getMe).not.toHaveBeenCalled()
  })
  it('does not trust persisted user roles before /auth/me succeeds', async () => {
    useAuthStore.setState({ user: { ...user, role: 'admin' }, token: 'persisted', isAuthenticated: true, verifiedToken: null })
    vi.mocked(getMe).mockResolvedValue(user)
    show(); expect(screen.queryByText('Protected Content')).not.toBeInTheDocument()
    expect(await screen.findByText('Protected Content')).toBeInTheDocument(); expect(useAuthStore.getState().user?.role).toBe('client')
  })
  it('restores a token-only session using the server user instead of requiring cached user JSON', async () => {
    useAuthStore.setState({ user: null, token: 'token-only', isAuthenticated: false, verifiedToken: null })
    vi.mocked(getMe).mockResolvedValue(user)
    show()
    expect(await screen.findByText('Protected Content')).toBeInTheDocument()
    expect(useAuthStore.getState().user?.id).toBe(user.id)
  })
  it('blocks protected content on a network failure and permits explicit retry', async () => {
    useAuthStore.setState({ user, token: 'persisted', isAuthenticated: true, verifiedToken: null })
    vi.mocked(getMe).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(user)
    show(); expect(await screen.findByRole('alert')).toHaveTextContent('暂时无法核验登录状态')
    expect(screen.queryByText('Protected Content')).not.toBeInTheDocument(); expect(useAuthStore.getState().token).toBe('persisted')
    await userEvent.click(screen.getByRole('button', { name: '重试' })); expect(await screen.findByText('Protected Content')).toBeInTheDocument()
  })
  it('clears an expired/revoked session when /auth/me returns 401', async () => {
    useAuthStore.setState({ user, token: 'expired', isAuthenticated: true, verifiedToken: null })
    vi.mocked(getMe).mockRejectedValue({ response: { status: 401 } })
    show(); expect(await screen.findByText('Login Page')).toBeInTheDocument(); expect(useAuthStore.getState().user).toBeNull()
  })
  it('ignores old restoration when a different session is installed', async () => {
    let resolve!: (value: typeof user) => void
    vi.mocked(getMe).mockReturnValue(new Promise(done => { resolve = done }))
    useAuthStore.setState({ user, token: 'old', isAuthenticated: true, verifiedToken: null })
    show()
    act(() => useAuthStore.getState().setSession({ ...user, id: 2, name: 'New' }, 'new'))
    await act(async () => resolve(user))
    expect(useAuthStore.getState().token).toBe('new'); expect(useAuthStore.getState().user?.id).toBe(2)
  })
})
