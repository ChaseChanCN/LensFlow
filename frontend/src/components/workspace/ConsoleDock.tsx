import { Fragment, useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react'

function makeRefractionMap(width: number, height: number) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d')
  if (!context) return null

  const map = context.createImageData(width, height)
  const radius = height / 2
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const pointX = x + 0.5
      const axisX = Math.min(width - radius, Math.max(radius, pointX))
      const dx = pointX - axisX
      const dy = y + 0.5 - radius
      const distance = Math.hypot(dx, dy)
      const strength = Math.max(0, Math.min(1, 1 - (radius - distance) / 4.5))
      const offset = (y * width + x) * 4
      // Bend the sample toward the capsule's axis, with the strongest bend at the rim.
      const bend = distance ? 127 * strength * strength / distance : 0
      map.data[offset] = 128 - dx * bend
      map.data[offset + 1] = 128 - dy * bend
      map.data[offset + 2] = 128
      map.data[offset + 3] = 255
    }
  }
  context.putImageData(map, 0, 0)
  return canvas.toDataURL('image/png')
}

const channels = [
  { name: 'red', scale: 2.8, matrix: '1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0' },
  { name: 'green', scale: 3.1, matrix: '0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0' },
  { name: 'blue', scale: 3.4, matrix: '0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0' },
]

export function ConsoleDock({ children }: { children: ReactNode }) {
  const id = `console-dock${useId()}`
  const surface = useRef<HTMLDivElement>(null)
  const [refraction, setRefraction] = useState<{ width: number; height: number; image: string }>()

  useEffect(() => {
    const element = surface.current
    if (!element || typeof ResizeObserver === 'undefined' || !CSS.supports('backdrop-filter', `url("#${id}")`) ||
      !CSS.supports('mask-composite', 'exclude')) return

    let previousWidth = 0
    let previousHeight = 0
    const observer = new ResizeObserver(() => {
      const bounds = element.getBoundingClientRect()
      const width = Math.round(bounds.width)
      const height = Math.round(bounds.height)
      if (height < 1 || width < height || (width === previousWidth && height === previousHeight)) return
      previousWidth = width
      previousHeight = height
      const image = makeRefractionMap(width, height)
      if (image) setRefraction({ width, height, image })
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [id])

  const style = refraction ? { '--dock-refraction': `url("#${id}")` } as CSSProperties : undefined

  return (
    <nav aria-label="主导航" className="console-topbar">
      <div className="console-topbar-inner" ref={surface} style={style}>{children}</div>
      {refraction && <svg className="console-dock-optics" aria-hidden="true" width="0" height="0" focusable="false">
        <defs>
          <filter id={id} x="0" y="0" width={refraction.width} height={refraction.height}
            filterUnits="userSpaceOnUse" colorInterpolationFilters="sRGB">
            <feImage href={refraction.image} x="0" y="0" width={refraction.width} height={refraction.height}
              preserveAspectRatio="none" result="refraction-map" />
            {channels.map(({ name, scale, matrix }) => <Fragment key={name}>
              <feDisplacementMap in="SourceGraphic" in2="refraction-map" scale={scale}
                xChannelSelector="R" yChannelSelector="G" result={`${name}-bend`} />
              <feColorMatrix in={`${name}-bend`} type="matrix" values={matrix} result={name} />
            </Fragment>)}
            <feBlend in="red" in2="green" mode="screen" result="red-green" />
            <feBlend in="red-green" in2="blue" mode="screen" />
          </filter>
        </defs>
      </svg>}
    </nav>
  )
}
