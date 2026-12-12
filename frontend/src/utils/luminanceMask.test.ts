import { expect, it } from 'vitest'
import { DEFAULT_ADVANCED, DEFAULT_LUMINANCE_MASK } from './advancedImageEdits'
import { DEFAULT_EDITS, editPixels, withAdvanced } from './imageEdit'

it('samples the input lightness and restricts masking to the selected tonal range', () => {
  const original = new Uint8ClampedArray([32, 32, 32, 255, 127, 127, 127, 255, 210, 210, 210, 255])
  const range = { ...DEFAULT_LUMINANCE_MASK, lower: 50, upper: 70, feather: 10, exposure_ev: 1 }
  const captured = new Float32Array(original.length / 4)
  const edited = editPixels(original, withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, luminance_mask: range }),
    3, { localLuminance: captured })
  expect(captured[1]).toBeCloseTo(127 / 255, 8)
  expect(edited[0]).toBe(original[0])
  expect(edited[4]).toBeGreaterThan(original[4])
  expect(edited[8]).toBe(original[8])
  const inverted = editPixels(original, withAdvanced(DEFAULT_EDITS, {
    ...DEFAULT_ADVANCED, luminance_mask: { ...range, invert: true },
  }), 3)
  expect(inverted[0]).toBeGreaterThan(original[0])
  expect(inverted[4]).toBe(original[4])
  expect(inverted[8]).toBeGreaterThan(original[8])
})
