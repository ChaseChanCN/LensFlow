import { expect, it } from 'vitest'
import { DEFAULT_ADVANCED } from './advancedImageEdits'
import { DEFAULT_EDITS, editPixels, isZeroEdit, pasteGlobalEdits, withAdvanced } from './imageEdit'

const width = 301, height = 221
function sampleScene() {
  const pixels = new Uint8ClampedArray(width * height * 4)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      let rgb = [24, 28, 36]
      if (Math.hypot(x - 96, y - 110) <= 16) rgb = [255, 228, 175]
      if (Math.hypot(x - 227, y - 110) <= 16) rgb = [115, 150, 188]
      pixels.set([...rgb, 255], 4 * (y * width + x))
    }
  }
  return pixels
}
const read = (pixels: Uint8ClampedArray, x: number, y: number) => {
  const offset = 4 * (y * width + x)
  return [...pixels.subarray(offset, offset + 3)]
}

it('spreads light from highlights without lifting remote shadows and keeps the source color', () => {
  const scene = sampleScene()
  const render = (glow: number, glow_radius: number, glow_threshold = 72) => editPixels(scene,
    withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, glow, glow_radius, glow_threshold }), width)
  const tight = render(100, 15)
  const wide = render(100, 78)
  const half = render(50, 78)
  expect(read(tight, 120, 110)).toEqual(read(scene, 120, 110))
  expect(read(wide, 120, 110)[0]).toBeGreaterThan(read(half, 120, 110)[0])
  expect(read(half, 120, 110)[0]).toBeGreaterThan(read(scene, 120, 110)[0])
  expect(read(wide, 120, 110)[0] - 24).toBeGreaterThan(read(wide, 120, 110)[2] - 36)
  expect(read(wide, 96, 110)[0]).toBe(255)
  expect(read(wide, 250, 110)).toEqual(read(scene, 250, 110))
  expect(read(render(100, 78, 40), 250, 110)[2]).toBeGreaterThan(36)
  expect(read(wide, 160, 20)).toEqual(read(scene, 160, 20))
})

it('keeps pre-effect color sampling neutral and copies the full glow settings across photos', () => {
  const scene = sampleScene()
  const controls = { glow: 80, glow_radius: 61, glow_threshold: 84, glow_warmth: 25 }
  const filled = withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, ...controls })
  expect(editPixels(scene, filled, width, { pointInput: true })).toEqual(scene)
  expect(pasteGlobalEdits(filled, DEFAULT_EDITS)).toMatchObject({ advanced: controls })
  const disabled = withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, ...controls, glow: 0 })
  expect(isZeroEdit(disabled)).toBe(true)
  expect(editPixels(scene, disabled, width)).toEqual(scene)
})

it('adjusts the halo color while keeping distant pixels untouched', () => {
  const scene = sampleScene()
  const render = (glow_warmth: number) => editPixels(scene, withAdvanced(DEFAULT_EDITS, {
    ...DEFAULT_ADVANCED, glow: 95, glow_radius: 78, glow_warmth,
  }), width)
  const warm = render(75), cool = render(-75)
  const [warmRed, warmGreen, warmBlue] = read(warm, 120, 110)
  const [coolRed, coolGreen, coolBlue] = read(cool, 120, 110)
  expect(warmRed).toBeGreaterThan(coolRed)
  expect(warmGreen).toBe(coolGreen)
  expect(warmBlue).toBeLessThan(coolBlue)
  expect(read(warm, 160, 20)).toEqual(read(scene, 160, 20))
  expect(read(cool, 160, 20)).toEqual(read(scene, 160, 20))
})
