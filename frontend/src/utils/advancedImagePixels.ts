import {
  COLOR_BANDS, type AdvancedEdits, type ColorBand, type LinearMask, type RadialMask, type LuminanceMask,
} from './advancedImageEdits'
import { makeToneCurve } from './toneCurve'
import { colorRangeWeights, hslChannel, pointColorTransform } from './pointColor'
import { brushCorrectionWeights } from './brushMask'
import type { BrushReference } from './brushAutoMask'

const MIX_BANDS = Object.entries(COLOR_BANDS) as [ColorBand, readonly [string, number]][]
const luma = (r: number, g: number, b: number) => 0.2126 * r + 0.7152 * g + 0.0722 * b
const clamp = (value: number) => Math.max(0, Math.min(1, value))
function smooth(low: number, high: number, value: number) {
  const t = clamp((value - low) / (high - low))
  return t * t * (3 - 2 * t)
}

export function linearMaskWeights(mask: Pick<LinearMask, 'angle' | 'position' | 'feather'>) {
  const angle = mask.angle * Math.PI / 180
  const axisX = Math.cos(angle), axisY = Math.sin(angle)
  const extent = Math.abs(axisX) + Math.abs(axisY)
  const center = mask.position / 100, halfFeather = mask.feather / 200
  return (x: number, y: number) => 1 - smooth(center - halfFeather, center + halfFeather,
    0.5 + (x * axisX + y * axisY) / extent)
}

export function radialMaskWeights(mask: Omit<RadialMask, 'exposure_ev' | 'temperature'>) {
  const angle = mask.angle * Math.PI / 180
  const cosine = Math.cos(angle), sine = Math.sin(angle)
  const centerX = mask.center_x / 100 - 0.5, centerY = mask.center_y / 100 - 0.5
  const radiusX = mask.radius_x / 100, radiusY = mask.radius_y / 100
  const inner = 1 - mask.feather / 100
  return (x: number, y: number) => {
    const dx = x - centerX, dy = y - centerY
    const distance = Math.hypot((dx * cosine + dy * sine) / radiusX, (dy * cosine - dx * sine) / radiusY)
    const outside = smooth(inner, 1, distance)
    return mask.invert ? outside : 1 - outside
  }
}

export function luminanceMaskWeights(mask: Pick<LuminanceMask, 'lower' | 'upper' | 'feather' | 'invert'>) {
  const low = mask.lower / 100, high = mask.upper / 100, fade = mask.feather * 0.0035
  const start = Math.max(0, low - fade), end = Math.min(1, high + fade)
  return (value: number) => {
    const weight = (low > 0 ? smooth(start, low, value) : 1) * (high < 1 ? 1 - smooth(high, end, value) : 1)
    return mask.invert ? 1 - weight : weight
  }
}

export type CurveHistogram = { rgb: Uint32Array; red: Uint32Array; green: Uint32Array; blue: Uint32Array }

export function sampleCurveInputs(histogram: CurveHistogram, value: number, r: number, g: number, b: number) {
  const bin = (input: number) => Math.min(63, Math.floor(clamp(input) * 64))
  histogram.rgb[bin(value)]++
  histogram.red[bin(r)]++
  histogram.green[bin(g)]++
  histogram.blue[bin(b)]++
}

function mixTable(mixer: AdvancedEdits['mixer']) {
  // Interpolate adjacent band centers, including across the 360°/0° seam.
  const table = new Float64Array(360 * 3)
  let bandIndex = 0
  for (let hue = 0; hue < 360; hue++) {
    if (bandIndex + 1 < MIX_BANDS.length && hue === MIX_BANDS[bandIndex + 1][1][1]) bandIndex++
    const [left, [, start]] = MIX_BANDS[bandIndex]
    const [right, [, end]] = MIX_BANDS[(bandIndex + 1) % MIX_BANDS.length]
    const fraction = (hue - start) / ((end || 360) - start)
    const a = mixer[left], b = mixer[right]
    for (const [offset, key] of (['hue', 'saturation', 'luminance'] as const).entries()) {
      const from = a?.[key] ?? 0
      table[hue * 3 + offset] = from + ((b?.[key] ?? 0) - from) * fraction
    }
  }
  return table
}

function gradingTint(grade?: { hue: number; saturation: number }) {
  if (!grade?.saturation) return [0, 0, 0]
  const angle = grade.hue * Math.PI / 180
  const r = Math.cos(angle), g = Math.cos(angle - 2 * Math.PI / 3), b = Math.cos(angle + 2 * Math.PI / 3)
  const y = luma(r, g, b)
  const amount = grade.saturation * 0.0014
  return [(r - y) * amount, (g - y) * amount, (b - y) * amount]
}

function noiseAt(x: number, y: number) {
  let hash = Math.imul(x + 1, 0x1f123bb5) ^ Math.imul(y + 1, 0x5f356495)
  hash = Math.imul(hash ^ (hash >>> 16), 0x45d9f3b)
  return ((hash ^ (hash >>> 16)) >>> 0) / 0xffffffff * 2 - 1
}

function grainAt(x: number, y: number) {
  const column = Math.floor(x), row = Math.floor(y)
  const horizontal = smooth(0, 1, x - column), vertical = smooth(0, 1, y - row)
  const top = noiseAt(column, row) * (1 - horizontal) + noiseAt(column + 1, row) * horizontal
  const bottom = noiseAt(column, row + 1) * (1 - horizontal) + noiseAt(column + 1, row + 1) * horizontal
  return top * (1 - vertical) + bottom * vertical
}

/** Mirrors backend/app/services/advanced_image_pixels.py. Input and output are display sRGB. */
export type PixelAnalysis = {
  histogram?: CurveHistogram; pointInput?: boolean; localLuminance?: Float32Array
  brushGeometry?: readonly [number, number]
  brushReference?: BrushReference
}

export function applyAdvancedPixels(source: Uint8ClampedArray, width: number, edit: AdvancedEdits,
  { histogram, pointInput, localLuminance, brushGeometry, brushReference }: PixelAnalysis = {}) {
  const result = new Uint8ClampedArray(source)
  const height = source.length / 4 / width
  const mask = edit.linear_mask
  const maskAt = mask && (mask.exposure_ev || mask.temperature) ? linearMaskWeights(mask) : undefined
  const radial = edit.radial_mask
  const radialAt = radial && (radial.exposure_ev || radial.temperature) ? radialMaskWeights(radial) : undefined
  const luminance = edit.luminance_mask
  const luminanceAtWeight = luminance && (luminance.exposure_ev || luminance.temperature) ? luminanceMaskWeights(luminance) : undefined
  const brush = brushCorrectionWeights(edit.brush_masks, ...(brushGeometry ?? [width, height] as const), brushReference)
  const mixed = Object.values(edit.mixer).some(mix => mix.hue || mix.saturation || mix.luminance)
  const mix = mixed ? mixTable(edit.mixer) : null
  const pointColors = pointInput ? undefined : pointColorTransform(edit.point_colors)
  const colorRange = edit.color_range_mask
  const colorRangeAt = !pointInput && colorRange && (colorRange.exposure_ev || colorRange.temperature)
    ? colorRangeWeights(colorRange) : undefined
  const shadowsTint = gradingTint(edit.grading.shadows)
  const midtonesTint = gradingTint(edit.grading.midtones)
  const highlightsTint = gradingTint(edit.grading.highlights)
  const grade = Object.values(edit.grading).some(entry => entry.saturation)
  const gradingPadding = (edit.grading_blending - 50) * 0.002
  const gradingShift = edit.grading_balance * 0.0022
  const small = Math.max(1, Math.round(Math.max(width, height) / 1800))
  const large = Math.max(small * 2, Math.round(Math.max(width, height) / 180))
  const radiusOffset = edit.sharpening_radius - 50
  const sharpRadius = small * (1 + radiusOffset * (radiusOffset < 0 ? 0.012 : 0.035))
  const sharpFloor = Math.floor(sharpRadius), sharpFraction = sharpRadius - sharpFloor
  const midpoint = 0.5 + (edit.vignette_midpoint - 50) * 0.006
  const featherEnd = midpoint + 0.9 + (edit.vignette_feather - 50) * 0.012
  const roundness = edit.vignette_roundness / 100
  const vignetteX = 1 + roundness * (roundness >= 0 ? Math.max(width / height, 1) - 1 : 0.35)
  const vignetteY = 1 + roundness * (roundness >= 0 ? Math.max(height / width, 1) - 1 : -0.35)
  const grainScale = 1100 * 2 ** (-0.035 * edit.grain_size)
  const grainX = grainScale * width / Math.max(width, height)
  const grainY = grainScale * height / Math.max(width, height)
  const roughness = edit.grain_roughness * 0.008
  const spatial = !!(edit.sharpening || edit.luminance_noise || edit.color_noise || edit.texture || edit.clarity)
  const compositeCurve = makeToneCurve(edit.curves.rgb)
  const redCurve = makeToneCurve(edit.curves.red)
  const greenCurve = makeToneCurve(edit.curves.green)
  const blueCurve = makeToneCurve(edit.curves.blue)

  const at = (x: number, y: number) => 4 * (y * width + x)
  const luminanceAt = (index: number) => luma(source[index], source[index + 1], source[index + 2]) / 255
  const crossLuminance = (x: number, y: number, radius: number) => (
    luminanceAt(at(Math.max(0, x - radius), y)) + luminanceAt(at(Math.min(width - 1, x + radius), y))
    + luminanceAt(at(x, Math.max(0, y - radius))) + luminanceAt(at(x, Math.min(height - 1, y + radius)))
  ) / 4

  for (let row = 0; row < height; row++) {
    const y = (row + 0.5) / height - 0.5
    for (let column = 0; column < width; column++) {
      const x = (column + 0.5) / width - 0.5
      const i = at(column, row)
      let r = source[i] / 255, g = source[i + 1] / 255, b = source[i + 2] / 255
      let light = luma(r, g, b)
      if (spatial) {
        const left = at(Math.max(0, column - small), row), right = at(Math.min(width - 1, column + small), row)
        const top = at(column, Math.max(0, row - small)), bottom = at(column, Math.min(height - 1, row + small))
        const neighbor = (luminanceAt(left) + luminanceAt(right) + luminanceAt(top) + luminanceAt(bottom)) / 4
        const fine = light - neighbor
        let detail = 0
        if (edit.sharpening) {
          let reference = neighbor
          if (sharpRadius !== small) {
            const from = sharpFloor === small ? neighbor : crossLuminance(column, row, sharpFloor)
            const to = sharpFraction ? crossLuminance(column, row, sharpFloor + 1) : from
            reference = from + (to - from) * sharpFraction
          }
          const sharp = light - reference
          const masking = edit.sharpening_masking / 100
          const maskWeight = 1 - masking * (1 - smooth(0.016 + 0.07 * masking, 0.09 + 0.24 * masking, Math.abs(sharp)))
          const boost = 1 + (edit.sharpening_detail - 50) * 0.012 * (1 - smooth(0.02, 0.2, Math.abs(sharp)))
          detail += sharp * edit.sharpening * 0.007 * maskWeight * boost
        }
        if (edit.luminance_noise) {
          const retain = 1 - edit.luminance_noise_contrast * 0.008 * smooth(0.025, 0.13, Math.abs(fine))
          const strength = 1 - smooth(0.035, 0.18 - (edit.luminance_noise_detail - 50) * 0.002, Math.abs(fine))
          detail -= fine * edit.luminance_noise * 0.008 * retain * strength
        }
        if (edit.texture || edit.clarity) {
          const wide = crossLuminance(column, row, large)
          detail += (neighbor - wide) * edit.texture * 0.005 + (light - wide) * edit.clarity * 0.006 * 4 * light * (1 - light)
        }
        if (edit.color_noise) {
          const amount = edit.color_noise * 0.008 * (1 - smooth(0.04, 0.2 - (edit.color_noise_detail - 50) * 0.002, Math.abs(fine)))
          let nr = (source[left] + source[right] + source[top] + source[bottom]) / 1020
          let ng = (source[left + 1] + source[right + 1] + source[top + 1] + source[bottom + 1]) / 1020
          let nb = (source[left + 2] + source[right + 2] + source[top + 2] + source[bottom + 2]) / 1020
          if (edit.color_noise_smoothness) {
            const radius = small * 2, blend = edit.color_noise_smoothness / 100
            const a = at(Math.max(0, column - radius), row), b = at(Math.min(width - 1, column + radius), row)
            const c = at(column, Math.max(0, row - radius)), d = at(column, Math.min(height - 1, row + radius))
            nr += blend * ((source[a] + source[b] + source[c] + source[d]) / 1020 - nr)
            ng += blend * ((source[a + 1] + source[b + 1] + source[c + 1] + source[d + 1]) / 1020 - ng)
            nb += blend * ((source[a + 2] + source[b + 2] + source[c + 2] + source[d + 2]) / 1020 - nb)
          }
          const nearbyY = luma(nr, ng, nb)
          r += amount * (nr - nearbyY - (r - light))
          g += amount * (ng - nearbyY - (g - light))
          b += amount * (nb - nearbyY - (b - light))
        }
        r += detail; g += detail; b += detail
        light = clamp(light + detail)
      }
      if (localLuminance) localLuminance[i / 4] = light
      const headroom = 4 * light * (1 - light)
      const tone = headroom * (
        edit.highlights * 0.0021 * smooth(0.40, 0.78, light)
        + edit.shadows * 0.0021 * (1 - smooth(0.18, 0.57, light))
      ) + edit.whites * 0.0025 * smooth(0.55, 1, light)
        + edit.blacks * 0.0022 * (1 - smooth(0, 0.47, light))
        + edit.dehaze * 0.002 * (light - 0.65)
      const maskWeight = maskAt?.(x, y) ?? 0
      const radialWeight = radialAt?.(x, y) ?? 0
      const luminanceWeight = luminanceAtWeight?.(light) ?? 0
      const temperature = (edit.temperature + maskWeight * (mask?.temperature ?? 0)
        + radialWeight * (radial?.temperature ?? 0) + luminanceWeight * (luminance?.temperature ?? 0)
        + (brush.temperatureAt?.(x + 0.5, y + 0.5) ?? 0)) * 0.002
      const tint = edit.tint * 0.0015
      const localExposure = maskWeight * (mask?.exposure_ev ?? 0) + radialWeight * (radial?.exposure_ev ?? 0)
        + luminanceWeight * (luminance?.exposure_ev ?? 0) + (brush.exposureAt?.(x + 0.5, y + 0.5) ?? 0)
      const exposure = localExposure ? 2 ** (localExposure / 2.2) : 1
      r = clamp((r + tone) * exposure * (1 + temperature + tint * 0.5))
      g = clamp((g + tone) * exposure * (1 - tint))
      b = clamp((b + tone) * exposure * (1 - temperature + tint * 0.5))

      if (edit.vibrance) {
        const y = luma(r, g, b)
        const chroma = Math.max(r, g, b) - Math.min(r, g, b)
        const gain = 1 + edit.vibrance * 0.008 * (edit.vibrance > 0 ? 1 - chroma : 1)
        r = clamp(y + (r - y) * gain)
        g = clamp(y + (g - y) * gain)
        b = clamp(y + (b - y) * gain)
      }
      if (mix) {
        const max = Math.max(r, g, b), min = Math.min(r, g, b), chroma = max - min
        if (chroma > 0.02) {
          let hue = (max === r ? ((g - b) / chroma + 6) % 6 : max === g ? (b - r) / chroma + 2 : (r - g) / chroma + 4) * 60
          let lightness = (max + min) / 2
          const baseHue = Math.floor(hue)
          const index = (baseHue % 360) * 3
          const next = ((baseHue + 1) % 360) * 3
          const fraction = hue - baseHue
          const hueShift = mix[index] + fraction * (mix[next] - mix[index])
          const saturationShift = mix[index + 1] + fraction * (mix[next + 1] - mix[index + 1])
          const luminanceShift = mix[index + 2] + fraction * (mix[next + 2] - mix[index + 2])
          const weight = smooth(0.02, 0.18, chroma)
          const saturation = clamp(chroma / (1 - Math.abs(2 * lightness - 1)) * (1 + saturationShift * weight / 100))
          lightness = clamp(lightness + luminanceShift * weight * 0.004 * (1 - Math.abs(2 * lightness - 1)))
          hue = (hue + hueShift * weight * 0.6 + 360) % 360
          const amplitude = saturation * Math.min(lightness, 1 - lightness)
          r = hslChannel(hue, 0, amplitude, lightness)
          g = hslChannel(hue, 8, amplitude, lightness)
          b = hslChannel(hue, 4, amplitude, lightness)
        }
      }
      if (pointInput) {
        result[i] = r * 255
        result[i + 1] = g * 255
        result[i + 2] = b * 255
        continue
      }
      const colorWeight = colorRangeAt?.(r, g, b) ?? 0
      const adjusted = pointColors?.(r, g, b)
      if (adjusted) [r, g, b] = adjusted
      if (colorWeight && colorRange) {
        const gain = 2 ** (colorWeight * colorRange.exposure_ev / 2.2)
        const warmth = colorWeight * colorRange.temperature * 0.002
        r = clamp(r * gain * (1 + warmth))
        g = clamp(g * gain)
        b = clamp(b * gain * (1 - warmth))
      }
      if (grade) {
        const y = luma(r, g, b) + gradingShift
        const shadow = 1 - smooth(0.12 - gradingPadding, 0.57 + gradingPadding, y)
        const highlight = smooth(0.43 - gradingPadding, 0.88 + gradingPadding, y)
        const mid = 1 - shadow - highlight
        r += shadow * shadowsTint[0] + mid * midtonesTint[0] + highlight * highlightsTint[0]
        g += shadow * shadowsTint[1] + mid * midtonesTint[1] + highlight * highlightsTint[1]
        b += shadow * shadowsTint[2] + mid * midtonesTint[2] + highlight * highlightsTint[2]
      }
      const beforeComposite = histogram ? luma(clamp(r), clamp(g), clamp(b)) : 0
      r = compositeCurve(r); g = compositeCurve(g); b = compositeCurve(b)
      if (histogram) sampleCurveInputs(histogram, beforeComposite, r, g, b)
      r = redCurve(r); g = greenCurve(g); b = blueCurve(b)
      r = clamp(r); g = clamp(g); b = clamp(b)
      if (edit.vignette) {
        const preserve = edit.vignette < 0 ? 1 - edit.vignette_highlights * 0.01 * smooth(0.58, 0.98, luma(r, g, b)) : 1
        const edge = preserve * edit.vignette * 0.006 * smooth(midpoint, featherEnd, 2 * Math.hypot(x * vignetteX, y * vignetteY))
        r += edge * (edge < 0 ? r : 1 - r)
        g += edge * (edge < 0 ? g : 1 - g)
        b += edge * (edge < 0 ? b : 1 - b)
      }
      const lightness = edit.grain ? luma(r, g, b) : 0
      const grain = edit.grain ? edit.grain * 0.0016 * (0.35 + 0.65 * 4 * lightness * (1 - lightness)) * (
        (1 - roughness) * grainAt((x + 0.5) * grainX, (y + 0.5) * grainY)
        + roughness * grainAt((x + 0.5) * grainX * 2.25 + 31, (y + 0.5) * grainY * 2.25 + 37)
      ) : 0
      result[i] = 255 * (r + grain)
      result[i + 1] = 255 * (g + grain)
      result[i + 2] = 255 * (b + grain)
    }
  }
  return result
}
