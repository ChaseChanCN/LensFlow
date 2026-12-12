export type ClippingWarnings = { shadows: boolean; highlights: boolean }

export function clippingAt(data: Uint8ClampedArray, i: number) {
  const r = data[i], g = data[i + 1], b = data[i + 2]
  if (r === 0 && g === 0 && b === 0) return 'shadows'
  if (r === 255 || g === 255 || b === 255) return 'highlights'
  return undefined
}

export function drawClippingWarnings(source: HTMLCanvasElement, target: HTMLCanvasElement, warnings: ClippingWarnings) {
  const pixels = source.getContext('2d')?.getImageData(0, 0, source.width, source.height)
  if (!pixels) return
  if (target.width !== source.width) target.width = source.width
  if (target.height !== source.height) target.height = source.height
  const context = target.getContext('2d')
  if (!context) return
  const marks = context.createImageData(target.width, target.height)
  for (let i = 0; i < pixels.data.length; i += 4) {
    const clipping = clippingAt(pixels.data, i)
    if (!clipping || !warnings[clipping]) continue
    const shadows = clipping === 'shadows'
    marks.data[i] = shadows ? 43 : 255
    marks.data[i + 1] = shadows ? 120 : 48
    marks.data[i + 2] = shadows ? 255 : 52
    marks.data[i + 3] = 195
  }
  context.putImageData(marks, 0, 0)
}
