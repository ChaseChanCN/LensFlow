import { useEffect, useMemo, useRef, useState } from 'react'
import { useAuthStore } from '@/stores/auth'
import { ThumbnailPool } from '@/components/photo-library/ThumbnailPool'
import { usePhotoCatalog } from '@/components/photo-library/usePhotoCatalog'

export function useOrderPhotoResources(orderId: number, thumbnailConcurrency = 4) {
  const user = useAuthStore(s => s.user)
  const token = useAuthStore(s => s.token)
  const allowed = user?.role === 'photographer' && !!token
  const catalog = usePhotoCatalog(allowed ? user.id : 0, orderId)
  const scope = `${user?.id ?? 0}:${orderId}:${token ?? ''}`
  const pool = useMemo(() => {
    // Authentication/order changes must dispose all previously owned object URLs.
    void scope
    return new ThumbnailPool(allowed, thumbnailConcurrency)
  }, [allowed, scope, thumbnailConcurrency])
  useEffect(() => { pool.activate(); return () => pool.dispose() }, [pool])
  const assets = catalog.data?.pages.flatMap(page => page.items) ?? []
  // Never render a mismatched response, even if a caller/cache was faulty.
  const invalid = assets.some(photo => photo.orderId !== orderId) || new Set(assets.map(photo => photo.id)).size !== assets.length
  return { catalog, pool, assets: invalid ? [] : assets, invalid, allowed }
}

/** Only subscribe to authenticated media/analysis while near the visible area. */
export function usePhotoVisibility() {
  const ref = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    if (!ref.current || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { rootMargin: '200px' })
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [])
  return { ref, visible }
}
