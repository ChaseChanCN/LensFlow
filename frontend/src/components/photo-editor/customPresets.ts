import { globalEditSnapshot, type ImageEdits } from '@/utils/imageEdit'

export const PRESET_NAME_LIMIT = 40
const PRESET_LIMIT = 60

export interface CustomPreset { id: string; name: string; parameters: ImageEdits }
export const presetPrefix = (userId: number) => `lensflow:photo-presets:v1:${userId}:`

export function readCustomPresets(userId: number, storage: Storage): CustomPreset[] {
  const prefix = presetPrefix(userId)
  const presets: CustomPreset[] = []
  for (let index = 0; index < storage.length; index++) {
    const key = storage.key(index)
    if (!key?.startsWith(prefix)) continue
    try {
      const item = JSON.parse(storage.getItem(key) ?? 'null') as CustomPreset | null
      if (!item || typeof item.id !== 'string' || key !== prefix + item.id
        || typeof item.name !== 'string' || !item.name.trim() || item.name.length > PRESET_NAME_LIMIT) continue
      presets.push({ id: item.id, name: item.name, parameters: globalEditSnapshot(item.parameters) })
    } catch {
      // A malformed entry does not hide the remaining presets.
    }
  }
  return presets.sort((left, right) => left.name.localeCompare(right.name, 'zh-CN') || left.id.localeCompare(right.id))
}

export function writeCustomPreset(userId: number, storage: Storage, id: string | undefined, name: string, edit: ImageEdits): CustomPreset {
  const trimmed = name.trim()
  if (!trimmed || trimmed.length > PRESET_NAME_LIMIT) throw new Error(`请输入 1–${PRESET_NAME_LIMIT} 字的预设名称。`)
  const existing = readCustomPresets(userId, storage)
  const nameKey = (value: string) => value.normalize('NFKC').toLocaleLowerCase()
  if (existing.some(item => item.id !== id && nameKey(item.name) === nameKey(trimmed))) throw new Error('已有同名预设。')
  if (!id && existing.length >= PRESET_LIMIT) throw new Error(`最多保存 ${PRESET_LIMIT} 个自建预设。`)
  if (id && !existing.some(item => item.id === id)) throw new Error('这个预设已移除，请重新选择。')
  const preset = { id: id ?? crypto.randomUUID(), name: trimmed, parameters: globalEditSnapshot(edit) }
  storage.setItem(presetPrefix(userId) + preset.id, JSON.stringify(preset))
  return preset
}

export function removeCustomPreset(userId: number, storage: Storage, id: string) {
  storage.removeItem(presetPrefix(userId) + id)
}
