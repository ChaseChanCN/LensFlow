export const ADVANCED_LIMITS = {
  highlights: [-100, 100, '高光'],
  shadows: [-100, 100, '阴影'],
  whites: [-100, 100, '白色色阶'],
  blacks: [-100, 100, '黑色色阶'],
  temperature: [-100, 100, '色温'],
  tint: [-100, 100, '色调'],
  vibrance: [-100, 100, '自然饱和度'],
  texture: [-100, 100, '纹理'],
  clarity: [-100, 100, '清晰度'],
  dehaze: [-100, 100, '去朦胧'],
  vignette: [-100, 100, '暗角'],
  vignette_midpoint: [0, 100, '暗角中点', 50],
  vignette_feather: [0, 100, '暗角羽化', 50],
  vignette_roundness: [-100, 100, '暗角圆度', 0],
  vignette_highlights: [0, 100, '暗角高光保留', 0],
  grain: [0, 100, '颗粒'],
  grain_size: [0, 100, '颗粒大小', 50],
  grain_roughness: [0, 100, '颗粒粗糙度', 50],
  glow: [0, 100, '辉光强度'],
  glow_radius: [0, 100, '辉光半径', 50],
  glow_threshold: [40, 98, '辉光阈值', 72],
  glow_warmth: [-100, 100, '辉光暖度', 0],
  sharpening: [0, 100, '锐化'],
  sharpening_radius: [0, 100, '锐化半径', 50],
  sharpening_detail: [0, 100, '锐化细节', 50],
  sharpening_masking: [0, 100, '锐化蒙版', 0],
  luminance_noise: [0, 100, '明度降噪'],
  luminance_noise_detail: [0, 100, '明度降噪细节', 50],
  luminance_noise_contrast: [0, 100, '明度降噪对比度', 0],
  color_noise: [0, 100, '色彩降噪'],
  color_noise_detail: [0, 100, '色彩降噪细节', 50],
  color_noise_smoothness: [0, 100, '色彩降噪平滑度', 0],
  grading_blending: [0, 100, '分级混合', 50],
  grading_balance: [-100, 100, '分级平衡', 0],
} as const

export const CURVE_CHANNELS = { rgb: 'RGB', red: '红', green: '绿', blue: '蓝' } as const
export const COLOR_BANDS = {
  red: ['红', 0], orange: ['橙', 30], yellow: ['黄', 60], green: ['绿', 120],
  aqua: ['青', 180], blue: ['蓝', 230], purple: ['紫', 275], magenta: ['洋红', 320],
} as const
export const TONE_BANDS = { shadows: '阴影', midtones: '中间调', highlights: '高光' } as const

export type AdvancedControl = keyof typeof ADVANCED_LIMITS
export type CurveChannel = keyof typeof CURVE_CHANNELS
export type ColorBand = keyof typeof COLOR_BANDS
export type ToneBand = keyof typeof TONE_BANDS
export type ColorMix = { hue: number; saturation: number; luminance: number }
export type SampleColor = [number, number, number]
export type PointColor = ColorMix & { rgb: SampleColor; range: number }
export const POINT_COLOR_LIMIT = 6
export type ColorGrade = { hue: number; saturation: number }
export type LinearMask = { angle: number; position: number; feather: number; exposure_ev: number; temperature: number }
export type RadialMask = { center_x: number; center_y: number; radius_x: number; radius_y: number; angle: number;
  feather: number; exposure_ev: number; temperature: number; invert: boolean }
export type LuminanceMask = { lower: number; upper: number; feather: number; exposure_ev: number; temperature: number; invert: boolean }
export type ColorRangeMask = { samples: SampleColor[]; range: number; feather: number; exposure_ev: number; temperature: number; invert: boolean }
export type BrushPoint = { x: number; y: number }
type BrushTip = { mode: 'paint' | 'erase'; size: number; feather: number; flow: number; density: number }
export type BrushSettings = BrushTip & { autoMask: boolean; tolerance: number }
export type BrushStroke = BrushTip & { auto_mask: number | null; points: BrushPoint[] }
export type BrushMask = { strokes: BrushStroke[]; exposure_ev: number; temperature: number }
export type BrushGroup = BrushMask & { id: string; name: string; enabled: boolean; amount: number }
export const BRUSH_LIMITS = { groups: 8, name: 32, strokes: 64, strokePoints: 256, points: 4096, size: 36 } as const
export type AdvancedEdits = Record<AdvancedControl, number> & {
  curves: Partial<Record<CurveChannel, Curve>>
  mixer: Partial<Record<ColorBand, ColorMix>>
  point_colors: readonly PointColor[]
  grading: Partial<Record<ToneBand, ColorGrade>>
  linear_mask: LinearMask | null
  radial_mask: RadialMask | null
  luminance_mask: LuminanceMask | null
  color_range_mask: ColorRangeMask | null
  brush_masks: readonly BrushGroup[]
}

export const NEUTRAL_MIX: Readonly<ColorMix> = Object.freeze({ hue: 0, saturation: 0, luminance: 0 })
export const NEUTRAL_GRADE: Readonly<ColorGrade> = Object.freeze({ hue: 0, saturation: 0 })
export const DEFAULT_MASK: Readonly<LinearMask> = Object.freeze({
  angle: 90, position: 45, feather: 55, exposure_ev: -0.5, temperature: 0,
})
export const DEFAULT_RADIAL_MASK: Readonly<RadialMask> = Object.freeze({
  center_x: 50, center_y: 50, radius_x: 28, radius_y: 32, angle: 0, feather: 55,
  exposure_ev: 0.4, temperature: 0, invert: false,
})
export const DEFAULT_LUMINANCE_MASK: Readonly<LuminanceMask> = Object.freeze({
  lower: 64, upper: 100, feather: 32, exposure_ev: -0.4, temperature: 0, invert: false,
})
export const DEFAULT_COLOR_RANGE = { range: 50, feather: 50, exposure_ev: 0, temperature: 0, invert: false } as const

const controls = Object.keys(ADVANCED_LIMITS) as AdvancedControl[]
const effectControls = controls.filter(key => key !== 'glow' && ADVANCED_LIMITS[key].length === 3)
const scalarDefaults = Object.fromEntries(controls.map(key => [key, ADVANCED_LIMITS[key][3] ?? 0])) as Record<AdvancedControl, number>
export const DEFAULT_ADVANCED: Readonly<AdvancedEdits> = Object.freeze({
  ...scalarDefaults, curves: Object.freeze({}), mixer: Object.freeze({}), point_colors: Object.freeze([]),
  grading: Object.freeze({}), linear_mask: null, radial_mask: null, luminance_mask: null, color_range_mask: null,
  brush_masks: Object.freeze([]),
})

function record(value: unknown, keys: readonly string[]): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || Object.keys(value).some(key => !keys.includes(key))) {
    throw new Error('高级调整包含无效字段')
  }
  return value as Record<string, unknown>
}

function bounded(value: unknown, min: number, max: number, integer = true): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max || (integer && !Number.isInteger(value))) {
    throw new Error('高级调整超出允许范围')
  }
  return value
}

const defaulted = (value: unknown, fallback: unknown): unknown => value === undefined ? fallback : value

function chromaticSample(value: unknown): SampleColor {
  if (!Array.isArray(value) || value.length !== 3) throw new Error('无效的取样颜色')
  const rgb = Array.from(value, value => bounded(value, 0, 255)) as SampleColor
  if (Math.max(...rgb) - Math.min(...rgb) < 8) throw new Error('请选择颜色更明显的区域')
  return rgb
}

function mapValues<K extends string, T>(value: unknown, labels: Record<K, unknown>, parse: (entry: unknown) => T) {
  const keys = Object.keys(labels) as K[]
  const source = record(value, keys)
  const result: Partial<Record<K, T>> = {}
  for (const key of keys) {
    if (Object.hasOwn(source, key)) result[key] = parse(source[key])
  }
  return result
}

export function validateAdvanced(value: AdvancedEdits): AdvancedEdits {
  const fields = record(value, [...controls, 'curves', 'mixer', 'point_colors', 'grading', 'linear_mask', 'radial_mask',
    'luminance_mask', 'color_range_mask', 'brush_mask', 'brush_masks'])
  const scalars = { ...scalarDefaults }
  for (const key of controls) {
    const [min, max] = ADVANCED_LIMITS[key]
    scalars[key] = bounded(defaulted(value[key], scalarDefaults[key]), min, max)
  }
  const curves = mapValues(defaulted(value.curves, {}), CURVE_CHANNELS, (entry): Curve => {
    if (Array.isArray(entry)) {
      if (entry.length !== 5) throw new Error('旧版曲线需要五个控制点')
      const points = Array.from(entry, point => bounded(point, 0, 100)) as LegacyCurve
      if (points.some((point, index) => index > 0 && point < points[index - 1])) throw new Error('旧版曲线控制点须依序排列')
      return points
    }
    const { points } = record(entry, ['points'])
    if (!Array.isArray(points) || points.length < 2 || points.length > CURVE_POINT_LIMIT) {
      throw new Error('曲线控制点数量超出范围')
    }
    const coordinates = Array.from(points, point => {
      const { x, y } = record(point, ['x', 'y'])
      return { x: bounded(x, 0, 1, false), y: bounded(y, 0, 1, false) }
    })
    if (coordinates[0].x !== 0 || coordinates[coordinates.length - 1].x !== 1
      || coordinates.some(({ x }, i) => i > 0 && x - coordinates[i - 1].x < CURVE_MIN_DISTANCE - 1e-9)) {
      throw new Error('曲线需要两个端点，且控制点的输入值不能重叠')
    }
    return { points: coordinates }
  })
  const mixer = mapValues(defaulted(value.mixer, {}), COLOR_BANDS, entry => {
    const fields = record(entry, ['hue', 'saturation', 'luminance'])
    return {
      hue: bounded(defaulted(fields.hue, 0), -100, 100),
      saturation: bounded(defaulted(fields.saturation, 0), -100, 100),
      luminance: bounded(defaulted(fields.luminance, 0), -100, 100),
    }
  })
  const samples = defaulted(value.point_colors, [])
  if (!Array.isArray(samples) || samples.length > POINT_COLOR_LIMIT) throw new Error('点颜色样本数量超出范围')
  const point_colors = Array.from(samples, sample => {
    const fields = record(sample, ['rgb', 'range', 'hue', 'saturation', 'luminance'])
    return {
      rgb: chromaticSample(fields.rgb), range: bounded(defaulted(fields.range, 50), 0, 100), hue: bounded(defaulted(fields.hue, 0), -100, 100),
      saturation: bounded(defaulted(fields.saturation, 0), -100, 100), luminance: bounded(defaulted(fields.luminance, 0), -100, 100),
    }
  })
  const grading = mapValues(defaulted(value.grading, {}), TONE_BANDS, entry => {
    const fields = record(entry, ['hue', 'saturation'])
    return { hue: bounded(defaulted(fields.hue, 0), 0, 360), saturation: bounded(defaulted(fields.saturation, 0), 0, 100) }
  })
  let mask = null
  if (value.linear_mask != null) {
    const fields = record(value.linear_mask, Object.keys(DEFAULT_MASK))
    mask = {
      angle: bounded(fields.angle, 0, 360),
      position: bounded(fields.position, 0, 100),
      feather: bounded(fields.feather, 5, 100),
      exposure_ev: bounded(fields.exposure_ev, -2, 2, false),
      temperature: bounded(fields.temperature, -100, 100),
    }
  }
  let radial = null
  if (value.radial_mask != null) {
    const fields = record(value.radial_mask, Object.keys(DEFAULT_RADIAL_MASK))
    const invert = defaulted(fields.invert, false)
    if (typeof invert !== 'boolean') throw new Error('无效的蒙版反转设置')
    radial = {
      center_x: bounded(fields.center_x, 0, 100), center_y: bounded(fields.center_y, 0, 100),
      radius_x: bounded(fields.radius_x, 5, 100), radius_y: bounded(fields.radius_y, 5, 100),
      angle: bounded(fields.angle, 0, 360), feather: bounded(fields.feather, 5, 100),
      exposure_ev: bounded(fields.exposure_ev, -2, 2, false), temperature: bounded(fields.temperature, -100, 100),
      invert,
    }
  }
  let luminance = null
  if (value.luminance_mask != null) {
    const fields = record(value.luminance_mask, Object.keys(DEFAULT_LUMINANCE_MASK))
    const lower = bounded(fields.lower, 0, 100), upper = bounded(fields.upper, 0, 100)
    const invert = defaulted(fields.invert, false)
    if (lower >= upper || typeof invert !== 'boolean') throw new Error('无效的亮度蒙版范围')
    luminance = {
      lower, upper, invert, feather: bounded(fields.feather, 5, 100),
      exposure_ev: bounded(fields.exposure_ev, -2, 2, false), temperature: bounded(fields.temperature, -100, 100),
    }
  }
  let colorRange = null
  if (value.color_range_mask != null) {
    const fields = record(value.color_range_mask, ['samples', ...Object.keys(DEFAULT_COLOR_RANGE)])
    const samples = fields.samples
    const invert = defaulted(fields.invert, false)
    if (!Array.isArray(samples) || !samples.length || samples.length > POINT_COLOR_LIMIT || typeof invert !== 'boolean') {
      throw new Error('无效的颜色范围蒙版')
    }
    colorRange = {
      samples: Array.from(samples, chromaticSample), invert,
      range: bounded(defaulted(fields.range, 50), 0, 100), feather: bounded(fields.feather, 5, 100),
      exposure_ev: bounded(fields.exposure_ev, -2, 2, false), temperature: bounded(fields.temperature, -100, 100),
    }
  }
  return { ...scalars, curves, mixer, point_colors, grading, linear_mask: mask, radial_mask: radial, luminance_mask: luminance,
    color_range_mask: colorRange, brush_masks: validateBrushGroups(fields.brush_masks, fields.brush_mask) }
}

const brushFields = ['strokes', 'exposure_ev', 'temperature']

function validateBrushGroups(value: unknown, legacy: unknown): BrushGroup[] {
  const groups = defaulted(value, [])
  if (!Array.isArray(groups) || groups.length > BRUSH_LIMITS.groups) throw new Error('画笔选区数量超出范围')
  if (legacy != null && groups.length) throw new Error('画笔参数包含重复格式')
  const ids = new Set<string>()
  let strokeCount = 0
  let pointCount = 0
  const parseStroke = (stroke: unknown): BrushStroke => {
    const { mode, size, feather, flow, density, auto_mask, points } = record(stroke,
      ['mode', 'size', 'feather', 'flow', 'density', 'auto_mask', 'points'])
    if (mode !== 'paint' && mode !== 'erase') throw new Error('无效的画笔模式')
    const ceiling = bounded(defaulted(density, 100), 1, 100)
    const tolerance = auto_mask == null ? null : bounded(auto_mask, 1, 100)
    if (mode === 'erase' && (ceiling !== 100 || tolerance !== null)) throw new Error('笔刷密度与自动蒙版仅用于涂抹')
    if (!Array.isArray(points) || !points.length || points.length > BRUSH_LIMITS.strokePoints) throw new Error('单笔轨迹点数量超出范围')
    pointCount += points.length
    if (pointCount > BRUSH_LIMITS.points) throw new Error('画笔轨迹点数量超出范围')
    return { mode, size: bounded(size, 1, BRUSH_LIMITS.size), feather: bounded(feather, 5, 100),
      flow: bounded(flow, 1, 100), density: ceiling, auto_mask: tolerance,
      points: Array.from(points, point => {
        const { x, y } = record(point, ['x', 'y'])
        return { x: bounded(x, 0, 1, false), y: bounded(y, 0, 1, false) }
      }) }
  }
  const parseMask = ({ strokes, exposure_ev, temperature }: Record<string, unknown>, minimum: number): BrushMask => {
    if (!Array.isArray(strokes) || strokes.length < minimum) throw new Error('画笔笔划数量超出范围')
    strokeCount += strokes.length
    if (strokeCount > BRUSH_LIMITS.strokes) throw new Error('画笔笔划数量超出范围')
    return { strokes: Array.from(strokes, parseStroke), exposure_ev: bounded(defaulted(exposure_ev, 0), -2, 2, false),
      temperature: bounded(defaulted(temperature, 0), -100, 100) }
  }
  if (legacy != null) return [{ id: 'brush-1', name: '画笔 1', enabled: true, amount: 100, ...parseMask(record(legacy, brushFields), 1) }]
  return Array.from(groups, item => {
    const group = record(item, ['id', 'name', 'enabled', 'amount', ...brushFields])
    const { id, name, enabled, amount } = group
    if (typeof id !== 'string' || !id.length || id.length > 48 || /[^a-z0-9-]/.test(id) || ids.has(id)
      || typeof name !== 'string' || !name.trim() || Array.from(name).length > BRUSH_LIMITS.name
      || typeof enabled !== 'boolean') throw new Error('无效的画笔选区')
    ids.add(id)
    return { id, name, enabled, amount: bounded(defaulted(amount, 100), 0, 100), ...parseMask(group, 0) }
  })
}

export function hasBrushEffect(group: BrushGroup): boolean {
  return group.enabled && group.amount > 0 && !!group.strokes.length && !!(group.exposure_ev || group.temperature)
}

export function hasAdvancedEffect(edit: AdvancedEdits): boolean {
  return !!edit.glow || hasAdvancedToneEffect(edit)
}

export function hasAdvancedToneEffect(edit: AdvancedEdits): boolean {
  return effectControls.some(key => edit[key] !== 0)
    || Object.values(edit.curves).some(curve => !isIdentityCurve(curve))
    || Object.values(edit.mixer).some(mix => mix.hue || mix.saturation || mix.luminance)
    || edit.point_colors.some(color => color.hue || color.saturation || color.luminance)
    || Object.values(edit.grading).some(grade => grade.saturation !== 0)
    || !!(edit.linear_mask?.exposure_ev || edit.linear_mask?.temperature)
    || !!(edit.radial_mask?.exposure_ev || edit.radial_mask?.temperature)
    || !!(edit.luminance_mask?.exposure_ev || edit.luminance_mask?.temperature)
    || !!(edit.color_range_mask?.exposure_ev || edit.color_range_mask?.temperature)
    || edit.brush_masks.some(hasBrushEffect)
}
import { CURVE_MIN_DISTANCE, CURVE_POINT_LIMIT, isIdentityCurve, type Curve, type LegacyCurve } from './toneCurve'

