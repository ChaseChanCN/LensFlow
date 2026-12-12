import { useEffect, useRef } from 'react'
import { Button } from '@/components/ui'
import { clippingAt, type ClippingWarnings } from './clippingWarnings'

const BINS = 64
export type Histogram = { channels: [Uint32Array, Uint32Array, Uint32Array]; black: number; white: number }

export function readHistogram(rendered: HTMLCanvasElement): Histogram | undefined {
  const scratch = document.createElement('canvas')
  const scale = Math.min(1, 192 / Math.max(rendered.width, rendered.height))
  scratch.width = Math.max(1, Math.round(scale * rendered.width))
  scratch.height = Math.max(1, Math.round(scale * rendered.height))
  const context = scratch.getContext('2d', { willReadFrequently: true })
  if (!context) return
  // Sample pixel values without resampling intermediate tones into hard clipping.
  context.imageSmoothingEnabled = false
  context.drawImage(rendered, 0, 0, scratch.width, scratch.height)
  const { data } = context.getImageData(0, 0, scratch.width, scratch.height)
  const channels: Histogram['channels'] = [new Uint32Array(BINS), new Uint32Array(BINS), new Uint32Array(BINS)]
  let black = 0, white = 0
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i], g = data[i + 1], b = data[i + 2]
    channels[0][r >> 2]++; channels[1][g >> 2]++; channels[2][b >> 2]++
    const clipping = clippingAt(data, i)
    if (clipping === 'shadows') black++
    if (clipping === 'highlights') white++
  }
  return { channels, black: 400 * black / data.length, white: 400 * white / data.length }
}

export function PhotoHistogram({ histogram, warnings, onToggle }: {
  histogram: Histogram; warnings: ClippingWarnings; onToggle: (channel: keyof ClippingWarnings) => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const context = canvas.current?.getContext('2d')
    if (!context?.canvas) return
    const { width, height } = context.canvas
    const max = Math.max(1, ...histogram.channels.flatMap(channel => [...channel]))
    const colors = ['rgba(255, 114, 107, 0.72)', 'rgba(107, 218, 148, 0.72)', 'rgba(112, 164, 255, 0.72)']
    context.clearRect(0, 0, width, height)
    histogram.channels.forEach((channel, index) => {
      context.fillStyle = colors[index]
      context.beginPath()
      context.moveTo(0, height)
      channel.forEach((value, bin) => context.lineTo(bin * width / (BINS - 1), height - Math.sqrt(value / max) * (height - 2)))
      context.lineTo(width, height)
      context.closePath()
      context.fill()
    })
  }, [histogram])
  return <section className="photo-editor-controls photo-histogram" aria-label="RGB 直方图">
    <h2>RGB 直方图</h2>
    <canvas ref={canvas} className="photo-histogram-graph" width={280} height={62} aria-hidden="true" />
    <div className="photo-histogram-values">
      <Button type="button" density="compact" variant="plain" size="sm" aria-pressed={warnings.shadows}
        aria-label="阴影剪切警示" aria-description={`纯黑 ${histogram.black.toFixed(1)}%`}
        title="蓝色标记纯黑像素（RGB 均为 0）" onClick={() => onToggle('shadows')}>
        <span aria-hidden="true" className="photo-clipping-swatch" data-kind="shadows" />纯黑 {histogram.black.toFixed(1)}%
      </Button>
      <Button type="button" density="compact" variant="plain" size="sm" aria-pressed={warnings.highlights}
        aria-label="高光剪切警示" aria-description={`高光剪切 ${histogram.white.toFixed(1)}%`}
        title="红色标记高光剪切（至少一个通道为 255）" onClick={() => onToggle('highlights')}>
        <span aria-hidden="true" className="photo-clipping-swatch" data-kind="highlights" />高光剪切 {histogram.white.toFixed(1)}%
      </Button>
    </div>
  </section>
}
