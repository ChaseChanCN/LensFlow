import type { ColorRangeMask, PointColor } from './advancedImageEdits'

function clamp(value: number) { return Math.max(0, Math.min(1, value)) }

function smooth(low: number, high: number, value: number) {
  const t = clamp((value - low) / (high - low))
  return t * t * (3 - 2 * t)
}

function hsl(r: number, g: number, b: number) {
  const maximum = Math.max(r, g, b), minimum = Math.min(r, g, b)
  const chroma = maximum - minimum
  const lightness = (maximum + minimum) / 2
  if (!chroma) return { hue: 0, saturation: 0, lightness, chroma }
  const hue = (maximum === r ? ((g - b) / chroma + 6) % 6
    : maximum === g ? (b - r) / chroma + 2 : (r - g) / chroma + 4) * 60
  return { hue, saturation: chroma / (1 - Math.abs(2 * lightness - 1)), lightness, chroma }
}

export function hslChannel(hue: number, offset: number, chroma: number, lightness: number) {
  const k = (offset + hue / 30) % 12
  return lightness - chroma * Math.max(-1, Math.min(k - 3, 9 - k, 1))
}

function rangeWeights(sample: Pick<PointColor, 'rgb' | 'range'>, feather = 0.5) {
  const anchor = hsl(sample.rgb[0] / 255, sample.rgb[1] / 255, sample.rgb[2] / 255)
  const range = sample.range / 100
  const hueLimit = 8 + 72 * range, saturationLimit = 0.12 + 0.64 * range, lightnessLimit = 0.10 + 0.55 * range
  return (color: ReturnType<typeof hsl>) => {
    const hueDistance = Math.abs(color.hue - anchor.hue)
    return (1 - smooth(hueLimit * (1 - feather), hueLimit, Math.min(hueDistance, 360 - hueDistance)))
      * (1 - smooth(saturationLimit * (1 - feather), saturationLimit, Math.abs(color.saturation - anchor.saturation)))
      * (1 - smooth(lightnessLimit * (1 - feather), lightnessLimit, Math.abs(color.lightness - anchor.lightness)))
      * smooth(0.02, 0.10, color.chroma)
  }
}

export function colorRangeWeights(mask: ColorRangeMask) {
  const samples = mask.samples.map(rgb => rangeWeights({ rgb, range: mask.range }, mask.feather / 100))
  return (r: number, g: number, b: number) => {
    const sample = hsl(r, g, b)
    let weight = 0
    for (const match of samples) weight = Math.max(weight, match(sample))
    return mask.invert ? 1 - weight : weight
  }
}

export function pointColorMask(sample: PointColor) {
  const weight = rangeWeights(sample)
  return (r: number, g: number, b: number) => weight(hsl(r, g, b))
}

/** Weights for overlapping samples are computed from the same input color. */
export function pointColorTransform(samples: readonly PointColor[]) {
  const active = samples.filter(sample => sample.hue || sample.saturation || sample.luminance)
    .map(sample => ({ sample, weight: rangeWeights(sample) }))
  if (!active.length) return undefined
  return (r: number, g: number, b: number): [number, number, number] | undefined => {
    const source = hsl(r, g, b)
    if (source.chroma <= 0.02) return
    let hueShift = 0, saturationShift = 0, luminanceShift = 0
    for (const { sample, weight } of active) {
      const amount = weight(source)
      hueShift += sample.hue * amount
      saturationShift += sample.saturation * amount
      luminanceShift += sample.luminance * amount
    }
    if (!hueShift && !saturationShift && !luminanceShift) return
    const hue = ((source.hue + hueShift * 0.6) % 360 + 360) % 360
    const saturation = clamp(source.saturation * (1 + saturationShift / 100))
    const lightness = clamp(source.lightness + luminanceShift * 0.004 * (1 - Math.abs(2 * source.lightness - 1)))
    const amplitude = saturation * Math.min(lightness, 1 - lightness)
    return [hslChannel(hue, 0, amplitude, lightness), hslChannel(hue, 8, amplitude, lightness), hslChannel(hue, 4, amplitude, lightness)]
  }
}
