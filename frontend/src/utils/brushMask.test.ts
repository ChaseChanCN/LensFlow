import { expect, it } from 'vitest'
import { BRUSH_LIMITS, DEFAULT_ADVANCED, validateAdvanced, type BrushGroup, type BrushStroke } from './advancedImageEdits'
import { brushCorrectionWeights, brushWeightAt, rasterizeBrush } from './brushMask'
import { makeBrushReference } from './brushAutoMask'
import { DEFAULT_EDITS, editPixels, isZeroEdit, withAdvanced } from './imageEdit'

const paint: BrushStroke = {
  mode: 'paint', size: 20, feather: 50, flow: 50, density: 100, auto_mask: null,
  points: [{ x: 0.25, y: 0.5 }, { x: 0.75, y: 0.5 }],
}
const erase: BrushStroke = {
  ...paint, mode: 'erase', flow: 100, size: 8, points: [{ x: 0.5, y: 0.5 }],
}
const group = (id: string, strokes: BrushStroke[], exposure_ev = 0, temperature = 0): BrushGroup => ({
  id, name: id, enabled: true, amount: 100, strokes, exposure_ev, temperature,
})

it('feathers an aspect-correct continuous stroke and applies flow once per gesture', () => {
  const reversal = { ...paint, points: [...paint.points, paint.points[0]] }
  const one = brushWeightAt(rasterizeBrush([reversal], 800, 400))
  const two = brushWeightAt(rasterizeBrush([reversal, reversal], 800, 400))
  expect(one(0.5, 0.5)).toBeCloseTo(0.5)
  expect(two(0.5, 0.5)).toBeCloseTo(0.75)
  expect(one(0.5, 0.575)).toBeCloseTo(one(0.7875, 0.5), 2)
  expect(one(0.5, 0.575)).toBeCloseTo(0.25, 2)
  expect(one(0.5, 0.625)).toBe(0)
  const cut = brushWeightAt(rasterizeBrush([reversal, erase], 800, 400))
  expect(cut(0.5, 0.5)).toBe(0)
  expect(cut(0.4, 0.5)).toBeCloseTo(0.5)
  expect(brushWeightAt(rasterizeBrush([erase, reversal], 800, 400))(0.5, 0.5)).toBeCloseTo(0.5)
})

it('applies exposure and temperature only within coverage and leaves neutral masks editable', () => {
  const source = new Uint8ClampedArray(100 * 60 * 4).fill(100)
  const read = (data: Uint8ClampedArray, x: number, y: number) => Array.from(data.slice((y * 100 + x) * 4, (y * 100 + x) * 4 + 3))
  const brush = group('brush-1', [paint, erase])
  const advanced = { ...DEFAULT_ADVANCED, brush_masks: [brush] }
  const neutral = withAdvanced(DEFAULT_EDITS, advanced)
  expect(isZeroEdit(neutral)).toBe(true)
  expect(editPixels(source, neutral, 100)).toEqual(source)
  const edited = editPixels(source, withAdvanced(DEFAULT_EDITS, {
    ...advanced, brush_masks: [{ ...brush, exposure_ev: 1, temperature: 35 }],
  }), 100)
  const [red, green, blue] = read(edited, 40, 30)
  expect(red).toBeGreaterThan(green)
  expect(green).toBeGreaterThan(blue)
  expect(blue).toBeGreaterThan(100)
  expect(read(edited, 50, 30)).toEqual([100, 100, 100])
  expect(read(edited, 40, 15)).toEqual([100, 100, 100])
})

it('rejects brush coordinates and aggregate point counts outside the supported range', () => {
  const advanced = { ...DEFAULT_ADVANCED, brush_masks: [group('brush-1', [paint])] }
  expect(validateAdvanced(advanced).brush_masks).toEqual(advanced.brush_masks)
  const invalidCoordinate = { ...paint, points: [{ x: 1.01, y: 0 }] }
  const full = { ...paint, points: Array.from({ length: BRUSH_LIMITS.strokePoints }, () => ({ x: 0, y: 1 })) }
  expect(() => validateAdvanced({ ...advanced, brush_masks: [group('brush-1', [invalidCoordinate])] })).toThrow()
  expect(() => validateAdvanced({ ...advanced, brush_masks: [group('brush-1', Array(9).fill(full)),
    group('brush-2', Array(8).fill(full))] })).toThrow('画笔轨迹点数量超出范围')
  expect(() => validateAdvanced({ ...advanced, brush_masks: [group('brush-1', []), group('brush-1', [])] })).toThrow()
})

it('preserves input pixels when group effects cancel and isolates disabled groups', () => {
  const source = new Uint8ClampedArray(100 * 60 * 4).fill(100)
  const stroke = (from: number, to: number): BrushStroke => ({
    ...paint, flow: 100, points: [{ x: from, y: 0.5 }, { x: to, y: 0.5 }],
  })
  const left = group('left', [stroke(0.22, 0.55)], 1, 20)
  const right = group('right', [stroke(0.45, 0.80)], -1, -20)
  const render = (brush_masks: BrushGroup[]) => editPixels(source, withAdvanced(DEFAULT_EDITS, {
    ...DEFAULT_ADVANCED, brush_masks,
  }), 100)
  const at = (data: Uint8ClampedArray, x: number) => Array.from(data.slice((3000 + x) * 4, (3000 + x) * 4 + 3))
  const both = render([left, right])
  const hidden = render([left, { ...right, enabled: false }])
  expect(at(both, 33)[0]).toBeGreaterThan(100)
  expect(at(both, 50)).toEqual([100, 100, 100])
  expect(at(both, 70)[0]).toBeLessThan(100)
  expect(at(both, 95)).toEqual([100, 100, 100])
  expect(at(hidden, 33)).toEqual(at(both, 33))
  expect(at(hidden, 50)[0]).toBeGreaterThan(100)
  expect(at(hidden, 70)).toEqual([100, 100, 100])
})

it('normalizes a legacy brush draft to one enabled group without changing its settings', () => {
  const { mode, size, feather, flow, points } = paint
  const brush_mask = { strokes: [{ mode, size, feather, flow, points }], exposure_ev: 1, temperature: 35 }
  const advanced = { ...DEFAULT_ADVANCED, brush_mask }
  const parsed = validateAdvanced(advanced)
  expect(parsed.brush_masks).toEqual([{ id: 'brush-1', name: '画笔 1', enabled: true, amount: 100, ...brush_mask, strokes: [paint] }])
  expect(parsed).not.toHaveProperty('brush_mask')
  expect(() => validateAdvanced({ ...advanced, brush_masks: parsed.brush_masks })).toThrow()
})

it('limits repeated flow with density without lowering stronger paint', () => {
  const low = { ...paint, density: 40 }
  const lower = { ...paint, density: 25, flow: 100 }
  const coverage = (strokes: BrushStroke[]) => brushWeightAt(rasterizeBrush(strokes, 640, 480))(0.5, 0.5)
  expect(coverage([low])).toBeCloseTo(0.2)
  expect(coverage([low, low, low])).toBeCloseTo(0.35)
  expect(coverage([low, low, low, lower])).toBeCloseTo(0.35)
  expect(coverage(Array(25).fill(low))).toBeCloseTo(0.4, 6)
  expect(coverage([low, low, erase, low])).toBeCloseTo(0.2)
})

it('scales only the chosen group correction with amount', () => {
  const left = group('left', [{ ...paint, flow: 100 }], 1.4, 45)
  const right = group('right', [{ ...paint, flow: 100 }], -0.6, -10)
  const sample = (amount: number) => brushCorrectionWeights([{ ...left, amount }, right], 640, 480)
  const full = sample(100), half = sample(50), zero = sample(0)
  expect(full.exposureAt?.(0.5, 0.5)).toBeCloseTo(0.8)
  expect(half.exposureAt?.(0.5, 0.5)).toBeCloseTo(0.1)
  expect(half.temperatureAt?.(0.5, 0.5)).toBeCloseTo(12.5)
  expect(zero.exposureAt?.(0.5, 0.5)).toBeCloseTo(-0.6)
  expect(zero.temperatureAt?.(0.5, 0.5)).toBeCloseTo(-10)
  expect(isZeroEdit(withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, brush_masks: [{ ...left, amount: 0 }] }))).toBe(true)
})

it('rejects invalid density, amount and density on an eraser', () => {
  for (const brush of [
    { ...group('brush-1', [paint]), amount: 101 },
    group('brush-1', [{ ...paint, density: 0 }]),
    group('brush-1', [{ ...erase, density: 40 }]),
  ]) expect(() => validateAdvanced({ ...DEFAULT_ADVANCED, brush_masks: [brush] })).toThrow()
})

it('restricts each automatic stroke to connected matches in the original colors', () => {
  const width = 320, height = 200
  const data = new Uint8ClampedArray(width * height * 4)
  for (let i = 0; i < width * height; i++) {
    const x = i % width
    data.set(x >= 128 && x < 176 ? [46, 100, 160, 255] : [180, 78, 66, 255], i * 4)
  }
  const ref = makeBrushReference({ data, width, height }, [width, height])
  const auto = { ...paint, auto_mask: 45, flow: 100 }
  const selected = brushWeightAt(rasterizeBrush([auto], width, height, ref))
  expect(selected(0.35, 0.5)).toBe(1)
  expect(selected(0.5, 0.5)).toBe(0)
  expect(selected(0.67, 0.5)).toBe(0)
  expect(brushWeightAt(rasterizeBrush([{ ...auto, auto_mask: null }], width, height))(0.67, 0.5)).toBe(1)
  const base = { ...DEFAULT_EDITS, saturation: -100 }
  const unpainted = editPixels(data, base, width)
  const output = editPixels(data, withAdvanced(base, {
    ...DEFAULT_ADVANCED, brush_masks: [group('auto', [auto], 1.2)],
  }), width)
  const channel = (x: number) => 4 * (100 * width + x)
  expect(output[channel(105)]).toBeGreaterThan(unpainted[channel(105)])
  expect(output[channel(153)]).toBe(unpainted[channel(153)])
  expect(output[channel(210)]).toBe(unpainted[channel(210)])
})

it('uses tolerance to include nearby neutral shades and validates saved auto settings', () => {
  const width = 80, height = 40
  const data = new Uint8ClampedArray(width * height * 4)
  for (let i = 0; i < width * height; i++) {
    const value = i % width < 40 ? 100 : 130
    data.set([value, value, value, 255], i * 4)
  }
  const ref = makeBrushReference({ data, width, height }, [width, height])
  const weight = (auto_mask: number) => brushWeightAt(rasterizeBrush([{ ...paint, auto_mask, flow: 100 }],
    width, height, ref))(0.65, 0.5)
  expect(weight(5)).toBe(0)
  expect(weight(70)).toBe(1)
  for (const stroke of [{ ...paint, auto_mask: 101 }, { ...erase, auto_mask: 45 }]) {
    expect(() => validateAdvanced({ ...DEFAULT_ADVANCED, brush_masks: [group('auto', [stroke])] })).toThrow()
  }
})
