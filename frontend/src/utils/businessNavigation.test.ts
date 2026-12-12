import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { businessListPosition, businessReturnLabel, orderBusinessPath, orderContext, orderReturn, rememberBusinessList, rememberOrderContext, safeBusinessReturn, withBusinessReturn } from './businessNavigation'
beforeEach(() => { sessionStorage.clear() })
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks() })

describe('internal return destination validation', () => {
  it.each(['/dashboard', '/company/status', '/company/members', '/platform/companies', '/bookings?status=pending', '/orders?stage=active', '/delivery-library?state=ready&view=list', '/orders/7/upload', '/orders/7/library?rating=5&colors=red&sort=rating_desc', '/orders/7/selection', '/orders/7/retouch', '/orders/7/delivery'])('preserves an allowed destination: %s', path => {
    expect(safeBusinessReturn(path, '/orders')).toBe(path)
  })
  it.each(['https://evil.example/orders', '//evil.example/orders', '/\\evil.example/orders', 'javascript:alert(1)', '/login', '/client', '/orders/0', '/orders/-1', '/orders/2147483648', '/orders/1/../2', '/orders/1%2f..%2f2', '/orders#outside', '/orders?stage=bad', '/orders?stage=active&stage=finished', '/orders?token=private', '/orders/7/library?rating=8', '/orders/7/library?rating=2&rating_min=3', '/orders/7/library?unknown=1', '/orders/7/analysis?returnTo=https%3A%2F%2Fevil.example', '/orders/7/analysis?returnTo=%2F%2Fevil.example', '/orders\n'])('rejects unsafe or malformed input: %s', path => {
    expect(safeBusinessReturn(path, '/orders')).toBe('/orders')
  })
  it('fails safely when candidate and fallback are both unsafe', () => {
    expect(safeBusinessReturn(null, 'https://evil.example')).toBe('/dashboard')
    expect(safeBusinessReturn('/' + 'a'.repeat(4097), '/orders')).toBe('/orders')
  })
  it('rejects duplicate and over-nested return parameters', () => {
    expect(safeBusinessReturn('/orders/7?returnTo=%2Forders&returnTo=%2Fdashboard', '/orders')).toBe('/orders')
    const nested = (path: string) => `/orders/7?${new URLSearchParams({ returnTo: path })}`
    expect(safeBusinessReturn(nested(nested(nested('/orders'))), '/orders')).toBe('/orders')
  })
  it('sanitizes a malicious source without discarding a valid target', () => {
    const result = new URL(withBusinessReturn('/bookings/5', 'https://evil.example'), 'https://lensflow.invalid')
    expect(result.pathname).toBe('/bookings/5'); expect(result.searchParams.get('returnTo')).toBe('/dashboard')
  })
})

describe('nested business and photo tool returns', () => {
  it('keeps a filtered list through an order and its analysis tool', () => {
    const path = orderBusinessPath(7, '/orders/7/analysis', '/orders?stage=delivery')
    const tool = new URL(path, 'https://lensflow.invalid'); expect(tool.pathname).toBe('/orders/7/analysis')
    const order = new URL(tool.searchParams.get('returnTo')!, 'https://lensflow.invalid')
    expect(order.pathname).toBe('/orders/7'); expect(order.searchParams.get('returnTo')).toBe('/orders?stage=delivery')
    expect(safeBusinessReturn(path, '/orders')).toBe(path)

    const editor = new URL(withBusinessReturn('/orders/7/photos/11/edit?from=analysis', tool.searchParams.get('returnTo')!), tool.origin)
    expect(editor.pathname).toBe('/orders/7/photos/11/edit')
    expect(editor.searchParams.get('from')).toBe('analysis')
    expect(withBusinessReturn('/orders/7/analysis', orderReturn(editor.searchParams.get('returnTo'), 7))).toBe(path)
  })
  it('preserves validated photo filters and comparison context', () => {
    const filters = 'rating_min=3&colors=red&sort=rating_desc'
    const path = `/orders/7/photos/11/edit?${new URLSearchParams({ from: 'library', library: filters, compare: '11,12' })}`
    const target = withBusinessReturn(path, `/orders/7/library?${filters}`); const url = new URL(target, 'https://lensflow.invalid')
    expect(url.searchParams.get('from')).toBe('library'); expect(url.searchParams.get('library')).toBe(filters)
    expect(url.searchParams.get('compare')).toBe('11,12'); expect(url.searchParams.get('returnTo')).toBe(`/orders/7/library?${filters}`)
    expect(safeBusinessReturn(target, '/orders')).toBe(target)
  })
  it('preserves a light table selection and rejects invalid source filters', () => {
    const path = `/orders/7/light-table?${new URLSearchParams({ a: '11', b: '12', library: 'pick=pick&sort=id_desc' })}`
    expect(safeBusinessReturn(path, '/orders')).toBe(path)
    expect(safeBusinessReturn('/orders/7/light-table?a=0&b=12', '/orders')).toBe('/orders')
    expect(safeBusinessReturn('/orders/7/photos/11/edit?from=library&library=rating%3D9', '/orders')).toBe('/orders')
  })
  it.each([
    '/orders/7/light-table?a=2147483648&b=12',
    '/orders/7/light-table?a=11&b=9007199254740992',
    '/orders/7/light-table?a=11&b=11',
    '/orders/7/light-table?a=11',
    '/orders/7/photos/11/edit?from=library&compare=2147483648,12',
    '/orders/7/photos/11/edit?from=library&compare=11,9007199254740992',
    '/orders/7/photos/11/edit?from=library&compare=11,11',
  ])('rejects invalid comparison photo identity: %s', path => {
    expect(safeBusinessReturn(path, '/orders')).toBe('/orders')
  })
  it('accepts distinct comparison photo IDs at the 32-bit boundary', () => {
    const lightTable = '/orders/7/light-table?a=2147483647&b=12'
    const editor = '/orders/7/photos/11/edit?from=library&compare=11,2147483647'
    expect(safeBusinessReturn(lightTable, '/orders')).toBe(lightTable)
    expect(safeBusinessReturn(editor, '/orders')).toBe(editor)
  })
  it.each([['/dashboard', '返回工作台'], ['/orders?stage=active', '返回订单列表'], ['/bookings?status=pending', '返回预约管理'], ['/bookings/5', '返回原预约'], ['/orders/7', '返回订单'], ['/orders/7/library', '返回照片图库'], ['/orders/7/light-table?a=11&b=12', '返回灯箱']])('names a stable parent for %s', (path, label) => {
    expect(businessReturnLabel(path)).toBe(label)
  })
})

describe('list and order context restoration', () => {
  it('restores loaded count and scroll only for the same filtered list', () => {
    vi.spyOn(window, 'scrollY', 'get').mockReturnValue(320); rememberBusinessList('/orders?stage=active', 36)
    expect(businessListPosition('/orders?stage=active')).toMatchObject({ visible: 36, y: 320 })
    expect(businessListPosition('/orders?stage=finished')).toBeNull(); rememberBusinessList('/orders?stage=active')
    expect(businessListPosition('/orders?stage=active')?.visible).toBe(36)
  })
  it('does not store unrelated pages or accept malformed saved list data', () => {
    rememberBusinessList('/company/members', 36); expect(businessListPosition('/company/members')).toBeNull()
    sessionStorage.setItem('lensflow.business-list-position.v1', JSON.stringify({ path: '/orders', visible: -1, y: 0, at: Date.now() }))
    expect(businessListPosition('/orders')).toBeNull(); sessionStorage.setItem('lensflow.business-list-position.v1', '{broken')
    expect(businessListPosition('/orders')).toBeNull()
  })
  it('keeps order context specific to its authoritative order id', () => {
    const path = withBusinessReturn('/orders/7', '/orders?stage=active'); rememberOrderContext(7, path)
    expect(orderContext(7)).toBe(path); expect(orderContext(8)).toBe('/orders/8'); rememberOrderContext(7, '/orders/8')
    expect(orderContext(7)).toBe(path)
  })
  it('expires optional memory without removing deep-link fallbacks', () => {
    vi.useFakeTimers(); rememberBusinessList('/bookings?status=pending', 24)
    rememberOrderContext(7, withBusinessReturn('/orders/7', '/orders?stage=active')); vi.advanceTimersByTime(30 * 60_000 + 1)
    expect(businessListPosition('/bookings?status=pending')).toBeNull(); expect(orderContext(7)).toBe('/orders/7')
  })
  it('rejects poisoned context and tolerates unavailable browser storage', () => {
    sessionStorage.setItem('lensflow.order-context.7', JSON.stringify({ path: 'https://evil.example', at: Date.now() }))
    expect(orderContext(7)).toBe('/orders/7'); vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('unavailable') })
    expect(() => rememberOrderContext(7, '/orders/7')).not.toThrow(); expect(() => rememberBusinessList('/orders')).not.toThrow()
  })
})


describe('tool returns stay in the actual order', () => {
  it('preserves this order and its original stage chain', () => {
    expect(orderReturn('/orders/7?returnTo=%2Forders%3Fstage%3Dactive', 7)).toBe('/orders/7?returnTo=%2Forders%3Fstage%3Dactive')
  })
  it.each(['/orders/9', '/orders/9?returnTo=%2Forders', '/orders/7/upload', '//evil.example'])('refuses a different object or invalid tool parent: %s', candidate => {
    rememberOrderContext(7, '/orders/7?returnTo=%2Forders%3Fstage%3Ddelivery')
    expect(orderReturn(candidate, 7)).toBe('/orders/7?returnTo=%2Forders%3Fstage%3Ddelivery')
  })
})

it('restores bounded order searches and sorting while rejecting unsupported values', () => {
  expect(safeBusinessReturn('/orders?stage=active&q=88&sort=id_asc','/orders')).toBe('/orders?stage=active&q=88&sort=id_asc')
  expect(safeBusinessReturn('/orders?sort=money','/orders')).toBe('/orders')
  expect(safeBusinessReturn('/orders?q='+ 'a'.repeat(101),'/orders')).toBe('/orders')
})
