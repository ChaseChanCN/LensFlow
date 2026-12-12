import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'

/** Portal positioning shared by the existing menu and select controls. */
export function useControlPopover(open: boolean, close: () => void, align: 'left' | 'right' = 'left', matchWidth = false) {
  const anchor = useRef<HTMLDivElement>(null)
  const popup = useRef<HTMLDivElement>(null)
  const [style, setStyle] = useState<CSSProperties>({ visibility: 'hidden' })
  useLayoutEffect(() => {
    if (!open) return
    const position = () => {
      if (!anchor.current || !popup.current) return
      const box = anchor.current.getBoundingClientRect()
      const width = Math.min(Math.max(matchWidth ? box.width : 200, popup.current.offsetWidth), window.innerWidth - 16)
      const below = window.innerHeight - box.bottom - 14
      const above = box.top - 14
      const upward = below < popup.current.scrollHeight && above > below
      const maxHeight = Math.max(40, Math.min(320, upward ? above : below))
      const height = Math.min(popup.current.scrollHeight, maxHeight)
      setStyle({ position: 'fixed', left: Math.max(8, Math.min(align === 'right' ? box.right - width : box.left, window.innerWidth - width - 8)),
        top: upward ? Math.max(8, box.top - height - 6) : box.bottom + 6, width, maxHeight, visibility: 'visible' })
    }
    position()
    window.addEventListener('resize', position)
    window.addEventListener('scroll', position, true)
    return () => { window.removeEventListener('resize', position); window.removeEventListener('scroll', position, true) }
  }, [open, align, matchWidth])
  useEffect(() => {
    if (!open) return
    const outside = (event: PointerEvent) => {
      if (!anchor.current?.contains(event.target as Node) && !popup.current?.contains(event.target as Node)) close()
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open, close])
  return { anchor, popup, style }
}
