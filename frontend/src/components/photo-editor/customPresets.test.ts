import { afterEach, expect, it } from 'vitest'
import { DEFAULT_ADVANCED, DEFAULT_MASK } from '@/utils/advancedImageEdits'
import { DEFAULT_EDITS, geometryOf, withAdvanced } from '@/utils/imageEdit'
import { presetPrefix, readCustomPresets, removeCustomPreset, writeCustomPreset } from './customPresets'

afterEach(() => localStorage.clear())

it('stores global color only, reloads by owner, supports rename and targeted removal', () => {
  const edit = withAdvanced(DEFAULT_EDITS, { ...DEFAULT_ADVANCED, highlights: -27, linear_mask: { ...DEFAULT_MASK } })
  edit.geometry.rotation_quadrants = 2
  const first = writeCustomPreset(41, localStorage, undefined, '柔调', edit)
  expect(geometryOf(first.parameters).rotation_quadrants).toBe(0)
  expect(first.parameters).toMatchObject({ advanced: { highlights: -27, linear_mask: null } })
  expect(readCustomPresets(41, localStorage)).toEqual([first])
  expect(readCustomPresets(42, localStorage)).toEqual([])
  const renamed = writeCustomPreset(41, localStorage, first.id, '冷色柔调', first.parameters)
  expect(readCustomPresets(41, localStorage)).toEqual([renamed])
  removeCustomPreset(41, localStorage, first.id)
  expect(readCustomPresets(41, localStorage)).toEqual([])
})

it('leaves readable presets available alongside a corrupt entry and rejects duplicate names', () => {
  const first = writeCustomPreset(41, localStorage, undefined, 'Studio', DEFAULT_EDITS)
  localStorage.setItem(presetPrefix(41) + 'malformed', '{')
  expect(readCustomPresets(41, localStorage)).toEqual([first])
  expect(() => writeCustomPreset(41, localStorage, undefined, ' Ｓtudio ', DEFAULT_EDITS)).toThrow('同名')
  expect(() => writeCustomPreset(42, localStorage, first.id, 'Invalid', DEFAULT_EDITS)).toThrow('移除')
})
