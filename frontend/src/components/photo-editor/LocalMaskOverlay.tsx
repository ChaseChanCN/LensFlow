import { useEffect, useRef } from 'react'
import type { ColorRangeMask, LinearMask, LuminanceMask, RadialMask } from '@/utils/advancedImageEdits'
import { linearMaskWeights, luminanceMaskWeights, radialMaskWeights } from '@/utils/advancedImagePixels'
import { colorRangeWeights } from '@/utils/pointColor'
import { brushWeightAt, type BrushCoverage } from '@/utils/brushMask'

const SIDE = 128

export type MaskLuminance = { values: Float32Array; width: number; height: number }

export function LocalMaskOverlay({ linear, radial, luminance, luminanceData, colorRange, colorData, brush }: {
  linear?: LinearMask | null; radial?: RadialMask | null
  luminance?: LuminanceMask | null; luminanceData?: MaskLuminance
  colorRange?: ColorRangeMask | null; colorData?: ImageData
  brush?: BrushCoverage
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const dimensions = colorData ?? luminanceData ?? brush
  const width = dimensions?.width ?? SIDE, height = dimensions?.height ?? SIDE
  useEffect(() => {
    const context = canvas.current?.getContext('2d')
    if (!context) return
    const pixels = context.createImageData(width, height)
    const linearAt = linear ? linearMaskWeights(linear) : undefined
    const radialAt = radial ? radialMaskWeights(radial) : undefined
    const luminanceAt = luminance && luminanceData ? luminanceMaskWeights(luminance) : undefined
    const colorAt = colorRange && colorData ? colorRangeWeights(colorRange) : undefined
    const brushAt = brush ? brushWeightAt(brush) : undefined
    const brushOnly = brush && dimensions === brush && !(linear || radial || luminanceAt || colorAt)
    for (let row = 0; row < height; row++) {
      for (let column = 0; column < width; column++) {
        const index = row * width + column
        const offset = index * 4
        pixels.data[offset] = 255
        pixels.data[offset + 1] = 54
        pixels.data[offset + 2] = 78
        const x = (column + 0.5) / width - 0.5, y = (row + 0.5) / height - 0.5
        const a = linearAt?.(x, y) ?? 0, b = radialAt?.(x, y) ?? 0
        const c = luminanceAt && luminanceData ? luminanceAt(luminanceData.values[index]) : 0
        const d = colorAt && colorData ? colorAt(colorData.data[offset] / 255, colorData.data[offset + 1] / 255, colorData.data[offset + 2] / 255) : 0
        const paint = brushOnly ? brush.values[index] : brushAt?.(x + 0.5, y + 0.5) ?? 0
        pixels.data[offset + 3] = 120 * (1 - (1 - a) * (1 - b) * (1 - c) * (1 - d) * (1 - paint))
      }
    }
    context.putImageData(pixels, 0, 0)
  }, [linear, radial, luminance, luminanceData, colorRange, colorData, brush, width, height])
  return <canvas ref={canvas} width={width} height={height} className="photo-mask-overlay"
    data-luminance={!!luminanceData || undefined} data-color-range={!!colorData || undefined}
    data-brush-mask={!!brush || undefined} aria-hidden="true" />
}
