import { useEffect, useRef } from 'react'
import type { PointColor } from '@/utils/advancedImageEdits'
import { pointColorMask } from '@/utils/pointColor'

export function PointRangeOverlay({ pixels, sample }: { pixels: ImageData; sample: PointColor }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const { width, height, data } = pixels
  useEffect(() => {
    const context = canvas.current?.getContext('2d')
    if (!context) return
    const output = context.createImageData(width, height)
    const weight = pointColorMask(sample)
    for (let i = 0; i < data.length; i += 4) {
      output.data[i] = 255
      output.data[i + 1] = 203
      output.data[i + 2] = 42
      output.data[i + 3] = 148 * weight(data[i] / 255, data[i + 1] / 255, data[i + 2] / 255)
    }
    context.putImageData(output, 0, 0)
  }, [width, height, data, sample])
  return <canvas className="photo-mask-overlay photo-point-range" width={width} height={height} ref={canvas} aria-hidden="true" />
}
