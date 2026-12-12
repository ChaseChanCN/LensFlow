import { describe, expect, it } from 'vitest'
import { DEFAULT_ADVANCED } from './advancedImageEdits'
import { DEFAULT_EDITS, editPixels, withAdvanced } from './imageEdit'
import { curvePoints, makeToneCurve } from './toneCurve'

describe('tone curves', () => {
  it('keeps old input positions and piecewise linear pixels', () => {
    const legacy = [0, 10, 61, 72, 100] as [number, number, number, number, number]
    expect(curvePoints(legacy)[2]).toEqual({ x: 0.5, y: 0.61 })
    expect(makeToneCurve(legacy)(0.375)).toBeCloseTo(0.355, 10)
  })

  it('honors a free input position and handles a local peak without overshoot', () => {
    const map = makeToneCurve({ points: [
      { x: 0, y: 0 }, { x: 0.4125, y: 0.9 }, { x: 0.7025, y: 0.25 }, { x: 1, y: 1 },
    ] })
    expect(map(0.4125)).toBeCloseTo(0.9, 5)
    expect(map(0.7025)).toBeCloseTo(0.25, 5)
    expect(map(0.52)).toBeLessThan(0.9)
    expect(map(0.52)).toBeGreaterThan(0.25)
  })

  it('samples composite input before RGB and channel input before each channel curve', () => {
    const pixels = new Uint8ClampedArray([90, 140, 180, 255])
    const histogram = { rgb: new Uint32Array(64), red: new Uint32Array(64), green: new Uint32Array(64), blue: new Uint32Array(64) }
    const curves = {
      rgb: { points: [{ x: 0, y: 0.5 }, { x: 1, y: 1 }] },
      red: { points: [{ x: 0, y: 0 }, { x: 1, y: 0 }] },
    }
    const rendered = editPixels(pixels, withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, curves }), 1, { histogram })
    expect(rendered[0]).toBe(0)
    expect(histogram.rgb.findIndex(Boolean)).toBe(Math.floor(64 * (0.2126 * 90 + 0.7152 * 140 + 0.0722 * 180) / 255))
    expect(histogram.red.findIndex(Boolean)).toBe(Math.floor(64 * (0.5 + 0.5 * 90 / 255)))
  })
})
