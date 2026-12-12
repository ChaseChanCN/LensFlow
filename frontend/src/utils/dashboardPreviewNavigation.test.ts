import { afterEach, describe, expect, it, vi } from 'vitest'
import { businessReturnLabel, orderBusinessPath, safeBusinessReturn } from './businessNavigation'
afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals() })
describe('local development preview navigation', () => {
  it('preserves a nested editor return to the localhost candidate', () => {
    vi.stubEnv('DEV', true)
    vi.stubGlobal('window', { location: { hostname: '127.0.0.1' } })
    const target = orderBusinessPath(7, '/orders/7/photos/11/edit?from=order', '/dev/dashboard-r3')
    const editor = new URL(target, 'https://lensflow.invalid')
    const order = new URL(editor.searchParams.get('returnTo')!, editor.origin)
    expect(order.searchParams.get('returnTo')).toBe('/dev/dashboard-r3')
    expect(businessReturnLabel('/dev/dashboard-r3')).toBe('返回工作台')
  })
  it('rejects candidate navigation outside development builds', () => {
    vi.stubEnv('DEV', false)
    vi.stubGlobal('window', { location: { hostname: 'localhost' } })
    expect(safeBusinessReturn('/dev/dashboard-r3', '/orders')).toBe('/orders')
  })
  it('rejects candidate navigation on a nonlocal development hostname', () => {
    vi.stubEnv('DEV', true)
    vi.stubGlobal('window', { location: { hostname: 'studio.example' } })
    expect(safeBusinessReturn('/dev/dashboard-r3', '/orders')).toBe('/orders')
  })
  it('retains strict query and path validation for the candidate', () => {
    vi.stubEnv('DEV', true)
    vi.stubGlobal('window', { location: { hostname: 'localhost' } })
    expect(safeBusinessReturn('/dev/dashboard-r3?company=4', '/orders')).toBe('/orders')
    expect(safeBusinessReturn('//localhost/dev/dashboard-r3', '/orders')).toBe('/orders')
  })
  it('allows only the local R2 fallback and keeps formal editor returns independent of preview routes', () => {
    vi.stubEnv('DEV', true)
    vi.stubGlobal('window', { location: { hostname: 'localhost' } })
    expect(safeBusinessReturn('/dev/dashboard-r2', '/orders')).toBe('/dev/dashboard-r2')
    expect(businessReturnLabel('/dev/dashboard-r2')).toBe('返回工作台')
    expect(safeBusinessReturn('/dev/dashboard-r2?role=admin', '/orders')).toBe('/orders')
    const editor = new URL(orderBusinessPath(7, '/orders/7/photos/11/edit?from=order', '/dashboard'), 'https://lensflow.invalid')
    expect(new URL(editor.searchParams.get('returnTo')!, editor.origin).searchParams.get('returnTo')).toBe('/dashboard')
    vi.stubEnv('DEV', false)
    expect(safeBusinessReturn('/dev/dashboard-r2', '/orders')).toBe('/orders')
    expect(safeBusinessReturn('/dashboard', '/orders')).toBe('/dashboard')
  })
})
