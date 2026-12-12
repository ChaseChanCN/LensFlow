import type { CSSProperties } from 'react'

const paths = {
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  list: 'M8 5h13M8 12h13M8 19h13M3 5h.1M3 12h.1M3 19h.1',
  rotateLeft: 'M4 9a8 8 0 1 1 0 6M4 4v5h5',
  rotateRight: 'M20 9a8 8 0 1 0 0 6M20 4v5h-5',
  rotateHalf: 'M4 12a8 8 0 0 1 16 0M20 7v5h-5M8 16h8v5H8z',
  flipHorizontal: 'M12 3v3m0 3v3m0 3v3m0 3v-1M3 6l6 4v7l-6 3zM21 6l-6 4v7l6 3z',
  flipVertical: 'M3 12h3m3 0h3m3 0h3m3 0h-1M6 3l4 6h7l3-6zM6 21l4-6h7l3 6z',
  crop: 'M6 3v15h15M3 6h15v15',
  reset: 'M4 9a8 8 0 1 1 0 6M4 4v5h5M12 8v5l3 2',
  undo: 'M8 5 3 10l5 5M3 10h11a7 7 0 0 1 7 7v2',
  redo: 'm16 5 5 5-5 5M21 10H10a7 7 0 0 0-7 7v2',
  minus: 'M5 12h14',
  plus: 'M5 12h14M12 5v14',
  fit: 'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M8 8h8v8H8z',
  check: 'm5 12 4 4L19 6',
  pending: 'M12 3a9 9 0 1 0 9 9 9 9 0 0 0-9-9M12 7v5l3 2',
  warning: 'm12 3 10 18H2zM12 9v5m0 3v1',
  cloudSave: 'M7 18H6a4 4 0 0 1-.8-7.9A7 7 0 0 1 19 9a4.5 4.5 0 0 1-1 9h-1M12 11v10m-3-3 3 3 3-3',
} as const

/** Decorative line icons. The owning control supplies its accessible name. */
export function Icon({ name, size = 16, className, style }: {
  name: keyof typeof paths; size?: number; className?: string; style?: CSSProperties
}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"
    className={className} style={style}><path d={paths[name]} /></svg>
}
