import type { AdvancedEdits } from './advancedImageEdits'

type GlowSettings = Pick<AdvancedEdits, 'glow' | 'glow_radius' | 'glow_threshold' | 'glow_warmth'>
const MAX_SIDE = 384
const clamp = (value: number, limit = 1) => Math.max(0, Math.min(limit, value))

function emitHighlights(source: Uint8ClampedArray, width: number, height: number, gridWidth: number,
  gridHeight: number, threshold: number) {
  const emitter = new Float32Array(gridWidth * gridHeight * 3)
  const dx = width / gridWidth, dy = height / gridHeight
  const scale = 1 / (255 * dx * dy)
  const low = threshold / 100, knee = Math.min(0.16, 1 - low)
  let hasLight = false
  for (let row = 0; row < gridHeight; row++) {
    const top = row * dy, bottom = (row + 1) * dy
    for (let column = 0; column < gridWidth; column++) {
      const left = column * dx, right = (column + 1) * dx
      let red = 0, green = 0, blue = 0
      for (let y = Math.floor(top); y < Math.min(height, Math.ceil(bottom)); y++) {
        const vertical = Math.min(bottom, y + 1) - Math.max(top, y)
        for (let x = Math.floor(left); x < Math.min(width, Math.ceil(right)); x++) {
          const i = (y * width + x) * 4
          const r = source[i], g = source[i + 1], b = source[i + 2]
          const light = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
          if (light <= low) continue
          const t = clamp((light - low) / knee)
          const horizontal = Math.min(right, x + 1) - Math.max(left, x)
          const weight = t * t * (3 - 2 * t) * vertical * horizontal
          red += r * weight
          green += g * weight
          blue += b * weight
        }
      }
      const offset = 3 * (row * gridWidth + column)
      emitter[offset] = red * scale
      emitter[offset + 1] = green * scale
      emitter[offset + 2] = blue * scale
      hasLight ||= red > 0 || green > 0 || blue > 0
    }
  }
  return hasLight ? emitter : undefined
}

/** Fractional box windows keep the radius responsive between grid pixels. */
function blurLines(source: Float32Array, target: Float32Array, width: number, height: number,
  radius: number, horizontal: boolean) {
  const length = horizontal ? width : height, lines = horizontal ? height : width
  const stride = horizontal ? 1 : width, lineStep = horizontal ? width : 1
  const whole = Math.floor(radius), fraction = radius - whole
  const divisor = 2 * radius + 1
  for (let line = 0; line < lines; line++) {
    for (let channel = 0; channel < 3; channel++) {
      const start = 3 * line * lineStep + channel
      const at = (index: number) => source[start + 3 * stride * clamp(index, length - 1)]
      let sum = 0
      for (let i = -whole; i <= whole; i++) sum += at(i)
      for (let i = 0; i < length; i++) {
        const entering = at(i + whole + 1)
        target[start + i * stride * 3] = Math.max(0, (sum + fraction * (at(i - whole - 1) + entering)) / divisor)
        sum += entering - at(i - whole)
      }
    }
  }
}

/** Apply the halo after tonal rendering, using a grid tied to the output frame. */
export function applyHighlightGlow(pixels: Uint8ClampedArray, width: number, height: number,
  frame: readonly [number, number], settings: GlowSettings) {
  if (!settings.glow) return
  const scale = Math.min(1, MAX_SIDE / Math.max(...frame))
  const gridWidth = Math.max(1, Math.round(frame[0] * scale))
  const gridHeight = Math.max(1, Math.round(frame[1] * scale))
  const field = emitHighlights(pixels, width, height, gridWidth, gridHeight, settings.glow_threshold)
  if (!field) return
  const intermediate = new Float32Array(field.length)
  const radius = Math.max(0.8, Math.min(gridWidth, gridHeight) * (0.004 + 0.074 * (settings.glow_radius / 100) ** 1.65))
  for (let pass = 0; pass < 3; pass++) {
    blurLines(field, intermediate, gridWidth, gridHeight, radius, true)
    blurLines(intermediate, field, gridWidth, gridHeight, radius, false)
  }

  const strength = settings.glow * 0.01
  const warmth = settings.glow_warmth * 0.0025
  const gain = [strength * (1 + warmth), strength, strength * (1 - warmth)]
  const horizontal = Array.from({ length: width }, (_, x) => {
    const position = clamp((x + 0.5) * gridWidth / width - 0.5, gridWidth - 1)
    const left = Math.floor(position)
    return { left: left * 3, right: Math.min(left + 1, gridWidth - 1) * 3, fraction: position - left }
  })
  for (let row = 0; row < height; row++) {
    const position = clamp((row + 0.5) * gridHeight / height - 0.5, gridHeight - 1)
    const y = Math.floor(position), fractionY = position - y
    const top = y * gridWidth * 3, bottom = Math.min(y + 1, gridHeight - 1) * gridWidth * 3
    for (let column = 0; column < width; column++) {
      const { left, right, fraction } = horizontal[column]
      const offset = (row * width + column) * 4
      for (let channel = 0; channel < 3; channel++) {
        const a = field[top + left + channel] * (1 - fraction) + field[top + right + channel] * fraction
        const b = field[bottom + left + channel] * (1 - fraction) + field[bottom + right + channel] * fraction
        const halo = Math.min(1, (a * (1 - fractionY) + b * fractionY) * gain[channel])
        pixels[offset + channel] += (255 - pixels[offset + channel]) * halo
      }
    }
  }
}
