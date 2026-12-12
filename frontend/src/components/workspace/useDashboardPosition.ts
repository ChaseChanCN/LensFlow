import { useEffect, useRef } from 'react'

/** Keep one short-lived position per verified user/workspace, without business data. */
export function useDashboardPosition(scope: string | undefined, ready: boolean) {
  const restored = useRef<string | undefined>(undefined)
  useEffect(() => {
    if (!scope || !ready || restored.current === scope) return
    restored.current = scope
    try {
      const saved = JSON.parse(sessionStorage.getItem('lensflow.dashboard-position.' + scope) ?? 'null')
      if (saved && Date.now() - saved.at < 30 * 60000 && Number.isFinite(saved.y) && saved.y >= 0) {
        const frame = requestAnimationFrame(() => window.scrollTo({ top: saved.y }))
        return () => cancelAnimationFrame(frame)
      }
    } catch { /* Navigation remains available without optional position storage. */ }
  }, [scope, ready])
  useEffect(() => {
    if (!scope || !ready) return
    const save = () => { try { sessionStorage.setItem('lensflow.dashboard-position.' + scope, JSON.stringify({ y: window.scrollY, at: Date.now() })) } catch { /* Optional only. */ } }
    window.addEventListener('scroll', save, { passive: true })
    return () => { window.removeEventListener('scroll', save); save() }
  }, [scope, ready])
}
