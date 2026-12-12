import { compareIds, parseFilters, serializeFilters } from './catalogFilters'

const root = 'https://lensflow.invalid'
const plain = new Set(['/dashboard', '/bookings', '/orders', '/delivery-library', '/company/status', '/company/members', '/company/storefront', '/platform/companies', '/account/security'])
// Development navigation only; authorization still comes from BusinessRoute and the API.
const localPreview = () => import.meta.env.DEV && typeof window !== 'undefined' && ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)
const stages = new Set(['all', 'active', 'delivery', 'finished'])
const bookingStates = new Set(['all', 'pending', 'confirmed', 'cancelled'])
const renditionStates = new Set(['queued', 'generating', 'storing', 'ready', 'failed'])

function checked(raw: unknown, depth = 0): string | null {
  if (typeof raw !== 'string' || !raw.startsWith('/') || raw.startsWith('//') || raw.length > 4096
    || raw.includes('\\') || [...raw].some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127) || depth > 2) return null
  try {
    const url = new URL(raw, root)
    if (url.origin !== root || url.hash || url.pathname !== raw.split('?')[0]) return null
    const path = url.pathname
    if (!plain.has(path) && !(['/dev/dashboard-r2', '/dev/dashboard-r3'].includes(path) && localPreview()) && !/^\/(?:bookings|orders)\/[1-9]\d*$/.test(path)
      && !/^\/orders\/[1-9]\d*\/(?:upload|library|light-table|analysis|retouch|selection|delivery|delivery-library)$/.test(path)
      && !/^\/orders\/[1-9]\d*\/photos\/[1-9]\d*\/edit$/.test(path)) return null
    if ([...path.matchAll(/\d+/g)].some(match => !Number.isSafeInteger(Number(match[0])) || Number(match[0]) > 2 ** 31 - 1)) return null
    const params = new URLSearchParams(url.search)
    if ([...params.keys()].some(key => params.getAll(key).length !== 1)) return null
    const back = params.get('returnTo')
    params.delete('returnTo')
    if (back !== null && !checked(back, depth + 1)) return null
    if (path.endsWith('/library')) {
      serializeFilters(parseFilters(params))
    } else {
      const allowed = path === '/orders' ? ['stage', 'q', 'sort'] : path === '/bookings' ? ['status']
        : path.endsWith('/delivery-library') || path === '/delivery-library' ? ['state', 'view']
          : path.endsWith('/edit') ? ['from', 'library', 'compare']
            : path.endsWith('/light-table') ? ['a', 'b', 'library'] : []
      if ([...params.keys()].some(key => !allowed.includes(key))) return null
      if (params.has('q') && (params.get('q')!.length > 100 || [...params.get('q')!].some(char => char.charCodeAt(0) < 32))) return null
      if (params.has('sort') && !['updated', 'created', 'id_desc', 'id_asc'].includes(params.get('sort')!)) return null
      if (params.has('stage') && !stages.has(params.get('stage')!)) return null
      if (params.has('status') && !bookingStates.has(params.get('status')!)) return null
      if (params.has('state') && !renditionStates.has(params.get('state')!)) return null
      if (params.has('view') && !['grid', 'list'].includes(params.get('view')!)) return null
      if (params.has('from') && !['order', 'library', 'analysis'].includes(params.get('from')!)) return null
      if (params.has('library')) parseFilters(new URLSearchParams(params.get('library')!))
      if (params.has('compare')) {
        const values = params.get('compare')!.split(',')
        if (values.length !== 2 || !compareIds(values[0], values[1]) || values.some(value => Number(value) > 2 ** 31 - 1)) return null
      }
      if (params.has('a') || params.has('b')) {
        if (!compareIds(params.get('a'), params.get('b')) || ['a', 'b'].some(key => Number(params.get(key)) > 2 ** 31 - 1)) return null
      }
    }
    return path + url.search
  } catch { return null }
}

/** Location restoration is navigation only; it never grants object authorization. */
export function safeBusinessReturn(raw: unknown, fallback: string): string {
  return checked(raw) ?? checked(fallback) ?? '/dashboard'
}
export function withBusinessReturn(target: string, returnTo: string): string {
  const safe = safeBusinessReturn(target, '/dashboard')
  const url = new URL(safe, root)
  url.searchParams.set('returnTo', safeBusinessReturn(returnTo, '/dashboard'))
  return safeBusinessReturn(url.pathname + url.search, safe)
}
export function businessReturnLabel(path: string, fallback = '返回业务列表'): string {
  const url = new URL(safeBusinessReturn(path, '/dashboard'), root)
  if (url.pathname === '/dashboard' || (['/dev/dashboard-r2', '/dev/dashboard-r3'].includes(url.pathname) && localPreview())) return '返回工作台'
  if (url.pathname === '/orders') return '返回订单列表'
  if (url.pathname === '/bookings') return '返回预约管理'
  if (/^\/bookings\/\d+$/.test(url.pathname)) return '返回原预约'
  if (/^\/orders\/\d+$/.test(url.pathname)) return '返回订单'
  if (url.pathname.endsWith('/library')) return '返回照片图库'
  if (url.pathname.endsWith('/light-table')) return '返回灯箱'
  return fallback
}
export function orderBusinessPath(orderId: number, target: string, source: string): string {
  const order = withBusinessReturn(`/orders/${orderId}`, source)
  return target.split('?')[0] === `/orders/${orderId}` ? order : withBusinessReturn(target, order)
}

const positionKey = 'lensflow.business-list-position.v1'
export function rememberBusinessList(path: string, visible?: number) {
  if (!['/orders', '/bookings'].includes(path.split('?')[0])) return
  try { sessionStorage.setItem(positionKey, JSON.stringify({ path: safeBusinessReturn(path, '/orders'), visible: visible ?? businessListPosition(path)?.visible ?? 12, y: window.scrollY, at: Date.now() })) } catch { /* Navigation stays usable without browser storage. */ }
}
export function businessListPosition(path: string): { visible: number; y: number } | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(positionKey) ?? 'null')
    return value && value.path === path && Date.now() - value.at < 30 * 60_000
      && Number.isSafeInteger(value.visible) && value.visible >= 1 && value.visible <= 10000
      && Number.isFinite(value.y) && value.y >= 0 ? value : null
  } catch { return null }
}

export function rememberOrderContext(orderId: number, path: string) {
  const safe = safeBusinessReturn(path, `/orders/${orderId}`)
  if (safe.split('?')[0] !== `/orders/${orderId}`) return
  try { sessionStorage.setItem(`lensflow.order-context.${orderId}`, JSON.stringify({ path: safe, at: Date.now() })) } catch { /* Optional navigation memory only. */ }
}
export function orderContext(orderId: number): string {
  const fallback = `/orders/${orderId}`
  try {
    const saved = JSON.parse(sessionStorage.getItem(`lensflow.order-context.${orderId}`) ?? 'null')
    const safe = saved && Date.now() - saved.at < 30 * 60_000 ? safeBusinessReturn(saved.path, fallback) : fallback
    return safe.split('?')[0] === fallback ? safe : fallback
  } catch { return fallback }
}

/** Tool pages return to their own order; a valid different order is not context. */
export function orderReturn(raw: unknown, orderId: number): string {
  const fallback = orderContext(orderId)
  const safe = safeBusinessReturn(raw, fallback)
  return safe.split('?')[0] === `/orders/${orderId}` ? safe : fallback
}
