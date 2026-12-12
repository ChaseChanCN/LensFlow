import { BRUSH_LIMITS, hasBrushEffect, type BrushGroup, type BrushStroke } from './advancedImageEdits'
import { brushGridSize, restrictBrushToColor, type BrushReference } from './brushAutoMask'

export type BrushCoverage = { width: number; height: number; values: Float32Array }

export function brushPointBudget(groups: readonly BrushGroup[]): number {
  const strokes = groups.flatMap(group => group.strokes)
  return strokes.length >= BRUSH_LIMITS.strokes ? 0 : Math.min(
    BRUSH_LIMITS.strokePoints, BRUSH_LIMITS.points - strokes.reduce((sum, stroke) => sum + stroke.points.length, 0),
  )
}

export function newBrushGroup(groups: readonly BrushGroup[]): BrushGroup {
  const names = new Set(groups.map(group => group.name))
  let number = 1
  while (names.has(`画笔 ${number}`)) number++
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
  return { id, name: `画笔 ${number}`, enabled: true, amount: 100, strokes: [], exposure_ev: 0, temperature: 0 }
}

export function unionBrushCoverage(groups: readonly BrushGroup[], width: number, height: number,
  reference?: BrushReference): BrushCoverage | undefined {
  let result: BrushCoverage | undefined
  for (const group of groups) {
    if (!group.strokes.length) continue
    const coverage = rasterizeBrush(group.strokes, width, height, reference)
    if (!result) {
      result = coverage
      continue
    }
    for (let i = 0; i < result.values.length; i++) {
      result.values[i] += (1 - result.values[i]) * coverage.values[i]
    }
  }
  return result
}

/** Blend group corrections on the same grid before sampling at the render size. */
export function brushCorrectionWeights(groups: readonly BrushGroup[], width: number, height: number, reference?: BrushReference) {
  const active = groups.filter(hasBrushEffect)
  if (active.length === 1) {
    const [group] = active
    const at = brushWeightAt(rasterizeBrush(group.strokes, width, height, reference))
    const factor = group.amount / 100
    const exposure = group.exposure_ev * factor, temperature = group.temperature * factor
    return {
      exposureAt: exposure ? (x: number, y: number) => at(x, y) * exposure : undefined,
      temperatureAt: temperature ? (x: number, y: number) => at(x, y) * temperature : undefined,
    }
  }
  let exposure: BrushCoverage | undefined
  let temperature: BrushCoverage | undefined
  for (const group of active) {
    const coverage = rasterizeBrush(group.strokes, width, height, reference)
    const factor = group.amount / 100
    const groupExposure = group.exposure_ev * factor, groupTemperature = group.temperature * factor
    if (groupExposure) exposure ??= { ...coverage, values: new Float32Array(coverage.values.length) }
    if (groupTemperature) temperature ??= { ...coverage, values: new Float32Array(coverage.values.length) }
    for (let i = 0; i < coverage.values.length; i++) {
      if (groupExposure && exposure) exposure.values[i] += coverage.values[i] * groupExposure
      if (groupTemperature && temperature) temperature.values[i] += coverage.values[i] * groupTemperature
    }
  }
  return { exposureAt: exposure && brushWeightAt(exposure), temperatureAt: temperature && brushWeightAt(temperature) }
}

export function rasterizeBrush(strokes: readonly BrushStroke[], photoWidth: number, photoHeight: number,
  reference?: BrushReference): BrushCoverage {
  const [width, height] = brushGridSize(photoWidth, photoHeight)
  const result = { width, height, values: new Float32Array(width * height) }
  for (const stroke of strokes) compositeBrushStroke(result, stroke, reference)
  return result
}

/** One stroke applies its flow once even when the path doubles back. */
export function compositeBrushStroke({ width, height, values }: BrushCoverage, stroke: BrushStroke,
  reference?: BrushReference) {
  if (stroke.auto_mask !== null && (reference?.width !== width || reference.height !== height)) return
  const coverage = new Float32Array(values.length)
  const radius = Math.max(1, Math.min(width, height) * stroke.size / 200)
  const feather = radius * stroke.feather / 100
  const inner = radius - feather
  const flow = stroke.flow / 100
  for (let index = 0; index < stroke.points.length; index++) {
    const start = stroke.points[Math.max(0, index - 1)]
    const end = stroke.points[index]
    const ax = start.x * width - 0.5, ay = start.y * height - 0.5
    const bx = end.x * width - 0.5, by = end.y * height - 0.5
    const left = Math.max(0, Math.ceil(Math.min(ax, bx) - radius))
    const right = Math.min(width - 1, Math.floor(Math.max(ax, bx) + radius))
    const top = Math.max(0, Math.ceil(Math.min(ay, by) - radius))
    const bottom = Math.min(height - 1, Math.floor(Math.max(ay, by) + radius))
    const dx = bx - ax, dy = by - ay, lengthSquared = dx * dx + dy * dy
    for (let y = top; y <= bottom; y++) {
      for (let x = left; x <= right; x++) {
        const offset = y * width + x
        if (coverage[offset] === 1) continue
        const along = lengthSquared ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / lengthSquared)) : 0
        const rx = x - ax - along * dx, ry = y - ay - along * dy
        const distance = Math.sqrt(rx * rx + ry * ry)
        const t = Math.max(0, Math.min(1, (distance - inner) / feather))
        coverage[offset] = Math.max(coverage[offset], 1 - t * t * (3 - 2 * t))
      }
    }
  }
  if (stroke.auto_mask !== null && reference) restrictBrushToColor(coverage, reference, stroke.points[0], stroke.auto_mask)
  const erase = stroke.mode === 'erase'
  const density = stroke.density / 100
  for (let index = 0; index < values.length; index++) {
    const strength = coverage[index] * flow
    if (strength) values[index] = erase ? values[index] * (1 - strength)
      : values[index] + Math.max(0, density - values[index]) * strength
  }
}

export function brushWeightAt({ width, height, values }: BrushCoverage) {
  return (x: number, y: number) => {
    const sx = Math.max(0, Math.min(width - 1, x * width - 0.5))
    const sy = Math.max(0, Math.min(height - 1, y * height - 0.5))
    const left = Math.floor(sx), right = Math.min(width - 1, left + 1)
    const top = Math.floor(sy), bottom = Math.min(height - 1, top + 1)
    const fx = sx - left, fy = sy - top
    const a = values[top * width + left] * (1 - fx) + values[top * width + right] * fx
    const b = values[bottom * width + left] * (1 - fx) + values[bottom * width + right] * fx
    return a * (1 - fy) + b * fy
  }
}
