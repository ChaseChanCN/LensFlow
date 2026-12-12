import type { BrushGroup, BrushPoint } from './advancedImageEdits'

const LONG_SIDE = 512
export type BrushReference = { width: number; height: number; values: Float32Array }

export function brushGridSize(photoWidth: number, photoHeight: number): [number, number] {
  const scale = LONG_SIDE / Math.max(photoWidth, photoHeight)
  return [Math.max(1, Math.round(photoWidth * scale)), Math.max(1, Math.round(photoHeight * scale))]
}

export function hasAutoBrushStrokes(groups: readonly BrushGroup[]): boolean {
  return groups.some(group => group.strokes.some(stroke => stroke.auto_mask !== null))
}

/** Prepare display-sRGB luminance and opponent channels from the unadjusted photo. */
export function makeBrushReference(source: { data: Uint8ClampedArray; width: number; height: number },
  geometry: readonly [number, number]): BrushReference {
  const [width, height] = brushGridSize(...geometry)
  const values = new Float32Array(width * height * 3)
  const dx = source.width / width, dy = source.height / height

  for (let row = 0; row < height; row++) {
    const top = row * dy, bottom = (row + 1) * dy
    for (let column = 0; column < width; column++) {
      const left = column * dx, right = (column + 1) * dx
      let red = 0, green = 0, blue = 0
      for (let y = Math.floor(top); y < Math.min(source.height, Math.ceil(bottom)); y++) {
        const vertical = Math.min(bottom, y + 1) - Math.max(top, y)
        for (let x = Math.floor(left); x < Math.min(source.width, Math.ceil(right)); x++) {
          const weight = vertical * (Math.min(right, x + 1) - Math.max(left, x))
          const index = (y * source.width + x) * 4
          red += source.data[index] * weight
          green += source.data[index + 1] * weight
          blue += source.data[index + 2] * weight
        }
      }
      const offset = (row * width + column) * 3, scale = 1 / (255 * dx * dy)
      values[offset] = (red * 0.2126 + green * 0.7152 + blue * 0.0722) * scale * 0.65
      values[offset + 1] = (red - green) * scale * 0.7
      values[offset + 2] = (blue - green) * scale * 0.7
    }
  }
  return { width, height, values }
}

/** Keep only color matches connected to the point where the stroke began. */
export function restrictBrushToColor(coverage: Float32Array, reference: BrushReference, point: BrushPoint, tolerance: number) {
  const { width, height, values } = reference
  const row = Math.min(height - 1, Math.floor(point.y * height))
  const column = Math.min(width - 1, Math.floor(point.x * width))
  const origin = row * width + column
  const baseLuma = values[origin * 3], baseRed = values[origin * 3 + 1], baseBlue = values[origin * 3 + 2]
  const core = 0.018 + tolerance * 0.0015
  const feather = 0.028 + tolerance * 0.0008
  const visited = new Uint8Array(coverage.length)
  const queue = new Int32Array(coverage.length)
  let tail = 0

  const visit = (index: number) => {
    if (visited[index] || !coverage[index]) return
    visited[index] = 1
    const offset = index * 3
    const distance = Math.hypot(values[offset] - baseLuma, values[offset + 1] - baseRed, values[offset + 2] - baseBlue)
    const fade = Math.min(1, Math.max(0, (distance - core) / feather))
    if (fade >= 1) return
    coverage[index] *= 1 - fade * fade * (3 - 2 * fade)
    visited[index] = 2
    queue[tail++] = index
  }
  visit(origin)
  for (let head = 0; head < tail; head++) {
    const index = queue[head], x = index % width
    if (x > 0) visit(index - 1)
    if (x < width - 1) visit(index + 1)
    if (index >= width) visit(index - width)
    if (index < coverage.length - width) visit(index + width)
  }
  for (let index = 0; index < coverage.length; index++) {
    if (visited[index] !== 2) coverage[index] = 0
  }
}
