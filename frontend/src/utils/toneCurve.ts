export type LegacyCurve = [number, number, number, number, number]
export type CurvePoint = { x: number; y: number }
export type FreeCurve = { points: CurvePoint[] }
export type Curve = LegacyCurve | FreeCurve

export const CURVE_POINT_LIMIT = 24
export const CURVE_MIN_DISTANCE = 0.001
const CURVE_RESOLUTION = 4096
const IDENTITY_POINTS = [{ x: 0, y: 0 }, { x: 1, y: 1 }] as const
export const LEGACY_IDENTITY = [0, 25, 50, 75, 100] as const

export function curvePoints(curve?: Curve): readonly CurvePoint[] {
  if (Array.isArray(curve)) return curve.map((y, i) => ({ x: i / 4, y: y / 100 }))
  return curve?.points ?? IDENTITY_POINTS
}

export function isIdentityCurve(curve: Curve): boolean {
  return Array.isArray(curve)
    ? curve.every((y, i) => y === LEGACY_IDENTITY[i])
    : curve.points.every(({ x, y }) => x === y)
}

/** Mirrors the shape-preserving piecewise cubic in backend/app/services/tone_curve.py. */
export function makeToneCurve(curve?: Curve): (value: number) => number {
  if (!curve) return value => value
  const clamp = (value: number) => Math.max(0, Math.min(1, value))
  if (Array.isArray(curve)) {
    return value => {
      const input = clamp(value) * 4
      const index = Math.min(3, Math.floor(input))
      return (curve[index] + (curve[index + 1] - curve[index]) * (input - index)) / 100
    }
  }
  const { points } = curve
  const secants = points.slice(1).map((right, i) => (right.y - points[i].y) / (right.x - points[i].x))
  const slopes = points.map((_, i) => {
    if (i === 0) return secants[0]
    if (i === points.length - 1) return secants[secants.length - 1]
    const left = secants[i - 1], right = secants[i]
    return left * right > 0 ? 2 * left * right / (left + right) : 0
  })
  let segment = 0
  const table = Float64Array.from({ length: CURVE_RESOLUTION + 1 }, (_, index) => {
    const x = index / CURVE_RESOLUTION
    while (segment < points.length - 2 && x > points[segment + 1].x) segment++
    const from = points[segment], to = points[segment + 1]
    const width = to.x - from.x, t = (x - from.x) / width, t2 = t * t, t3 = t2 * t
    return (2 * t3 - 3 * t2 + 1) * from.y + (t3 - 2 * t2 + t) * width * slopes[segment]
      + (-2 * t3 + 3 * t2) * to.y + (t3 - t2) * width * slopes[segment + 1]
  })
  return value => {
    const x = clamp(value) * CURVE_RESOLUTION
    const index = Math.min(CURVE_RESOLUTION - 1, Math.floor(x))
    return table[index] + (table[index + 1] - table[index]) * (x - index)
  }
}
