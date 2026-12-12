import { expect, it } from 'vitest'
import { DEFAULT_ADVANCED } from './advancedImageEdits'
import { DEFAULT_EDITS, editPixels, withAdvanced } from './imageEdit'

it('shifts and widens grading transitions while keeping empty grades neutral', () => {
  const midtone = new Uint8ClampedArray([128, 128, 128, 255])
  const grading = { highlights: { hue: 0, saturation: 100 } }
  const render = (blending: number, balance: number) =>
    editPixels(midtone, withAdvanced(DEFAULT_EDITS, {
      ...DEFAULT_ADVANCED, grading, grading_blending: blending, grading_balance: balance,
    }))[0]
  expect(render(85, 0)).toBeGreaterThan(render(15, 0))
  expect(render(50, 70)).toBeGreaterThan(render(50, 0))
  expect(render(50, 0)).toBeGreaterThan(render(50, -70))
  expect(editPixels(midtone, withAdvanced(DEFAULT_EDITS, {
    ...DEFAULT_ADVANCED, grading_blending: 85, grading_balance: 80,
  }))).toEqual(midtone)
})
