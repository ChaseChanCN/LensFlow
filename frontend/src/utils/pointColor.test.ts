import { expect, it } from 'vitest'
import { DEFAULT_ADVANCED, DEFAULT_MASK, DEFAULT_RADIAL_MASK, DEFAULT_LUMINANCE_MASK, DEFAULT_COLOR_RANGE, type PointColor } from './advancedImageEdits'
import { DEFAULT_EDITS, editPixels, geometryOf, pasteGlobalEdits, withAdvanced } from './imageEdit'
import { pointColorMask } from './pointColor'

const sample: PointColor = { rgb: [210, 55, 60], range: 20, hue: 60, saturation: 0, luminance: 0 }

it('selects adjacent red hues across the wrap and excludes gray and blue', () => {
  const weight = pointColorMask(sample)
  expect(weight(210 / 255, 60 / 255, 55 / 255)).toBeGreaterThan(0.9)
  expect(weight(0.5, 0.5, 0.5)).toBe(0)
  expect(weight(55 / 255, 60 / 255, 210 / 255)).toBe(0)
  const pixels = new Uint8ClampedArray([210, 55, 60, 255, 55, 60, 210, 255, 128, 128, 128, 255])
  const edits = withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, point_colors: [sample] })
  const adjusted = editPixels(pixels, edits, 3)
  expect(adjusted[1]).toBeGreaterThan(100)
  expect(adjusted.slice(4)).toEqual(pixels.slice(4))
  expect(editPixels(pixels, edits, 3, { pointInput: true })).toEqual(pixels)
})

it('pastes color and samples while keeping target geometry and local masks', () => {
  const source = withAdvanced({ ...DEFAULT_EDITS, exposure_ev: 0.7 }, {
    ...DEFAULT_ADVANCED, linear_mask: { ...DEFAULT_MASK }, point_colors: [sample], shadows: 13,
    brush_masks: [{ id: 'source', name: '原图画笔', enabled: true, amount: 100, exposure_ev: 1, temperature: 0, strokes: [
      { mode: 'paint', size: 24, feather: 60, flow: 100, density: 100, auto_mask: null, points: [{ x: 0.3, y: 0.1 }] },
    ] }],
  })
  const target = withAdvanced(DEFAULT_EDITS, {
    ...DEFAULT_ADVANCED, linear_mask: { ...DEFAULT_MASK, angle: 123 },
    radial_mask: { ...DEFAULT_RADIAL_MASK, invert: true }, luminance_mask: { ...DEFAULT_LUMINANCE_MASK },
    color_range_mask: { ...DEFAULT_COLOR_RANGE, samples: [sample.rgb], exposure_ev: -0.3 }, grain: 15,
    brush_masks: [{ id: 'target', name: '目标选区', enabled: false, amount: 55, exposure_ev: -1, temperature: 1, strokes: [
      { mode: 'paint', size: 9, feather: 20, flow: 60, density: 35, auto_mask: 55, points: [{ x: 0.8, y: 0.9 }] },
    ] }, { id: 'target-empty', name: '待涂抹', enabled: true, amount: 100, exposure_ev: 0, temperature: 0, strokes: [] }],
  })
  target.geometry = { ...target.geometry, rotation_quadrants: 1, flip_vertical: true }
  const pasted = pasteGlobalEdits(source, target)
  expect(pasted).toMatchObject({ exposure_ev: 0.7, advanced: {
    point_colors: [sample], shadows: 13, linear_mask: target.advanced.linear_mask,
    radial_mask: target.advanced.radial_mask, luminance_mask: target.advanced.luminance_mask,
    color_range_mask: target.advanced.color_range_mask, brush_masks: target.advanced.brush_masks, grain: 0,
  } })
  expect(geometryOf(pasted)).toEqual(target.geometry)
})

it('masks sampled colors independently of point corrections and inverts to their complement', () => {
  const pixels = new Uint8ClampedArray([210, 55, 60, 255, 55, 210, 60, 255, 55, 60, 210, 255])
  const mask = { ...DEFAULT_COLOR_RANGE, samples: [[210, 55, 60], [55, 210, 60]] as [number, number, number][],
    exposure_ev: 0.5, range: 15 }
  const edit = withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, color_range_mask: mask })
  const result = editPixels(pixels, edit, 3)
  expect(result[1]).toBeGreaterThan(pixels[1])
  expect(result[5]).toBeGreaterThan(pixels[5])
  expect(result.slice(8)).toEqual(pixels.slice(8))
  expect(editPixels(pixels, edit, 3, { pointInput: true })).toEqual(pixels)
  const inverted = editPixels(pixels, withAdvanced(DEFAULT_EDITS, {
    ...DEFAULT_ADVANCED, color_range_mask: { ...mask, invert: true },
  }), 3)
  expect(inverted.slice(0, 8)).toEqual(pixels.slice(0, 8))
  expect(inverted[9]).toBeGreaterThan(pixels[9])
})
