import { useEffect, useId, useState } from 'react'
import { Button } from '@/components/ui'
import { pasteGlobalEdits, type ImageEdits } from '@/utils/imageEdit'
import {
  PRESET_NAME_LIMIT, presetPrefix, readCustomPresets, removeCustomPreset, writeCustomPreset, type CustomPreset,
} from './customPresets'

export function CustomPresetPanel({ userId, edit, onApply }: {
  userId: number; edit: ImageEdits; onApply: (edit: ImageEdits) => void
}) {
  const inputId = useId(), selectId = useId()
  const [presets, setPresets] = useState<CustomPreset[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [mode, setMode] = useState<'create' | 'rename' | 'remove'>()
  const [editingId, setEditingId] = useState<string>()
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const selected = presets.find(preset => preset.id === selectedId) ?? presets[0]
  const editing = presets.find(preset => preset.id === editingId)

  useEffect(() => {
    const read = () => {
      try { setPresets(readCustomPresets(userId, window.localStorage)) }
      catch { setError('此浏览器暂时无法读取自建预设。') }
    }
    read()
    const sync = (event: StorageEvent) => {
      if (!event.key || event.key.startsWith(presetPrefix(userId))) read()
    }
    window.addEventListener('storage', sync)
    return () => window.removeEventListener('storage', sync)
  }, [userId])

  const start = (next: typeof mode) => {
    setName(next === 'rename' ? selected?.name ?? '' : '')
    setEditingId(next === 'rename' || next === 'remove' ? selected?.id : undefined)
    setError('')
    setMessage('')
    setMode(next)
  }
  const submit = () => {
    try {
      const storage = window.localStorage
      if ((mode === 'rename' || mode === 'remove') && !editing) throw new Error('这个预设已移除，请重新选择。')
      if (mode === 'remove' && editing) {
        removeCustomPreset(userId, storage, editing.id)
        setMessage('预设已删除。')
      } else if (mode === 'create' || (mode === 'rename' && editing)) {
        const renamed = mode === 'rename' ? editing : undefined
        const saved = writeCustomPreset(userId, storage, renamed?.id, name, renamed?.parameters ?? edit)
        setSelectedId(saved.id)
        setMessage(renamed ? '预设已重命名。' : '预设已保存到此浏览器。')
      }
      setPresets(readCustomPresets(userId, storage))
      setError('')
      setMode(undefined)
    } catch (caught) {
      setError(caught instanceof Error && !(caught instanceof DOMException)
        ? caught.message : '此浏览器暂时无法写入预设。')
    }
  }

  return <div className="photo-custom-presets">
    <p className="photo-editor-note">自建预设保存在此浏览器，可用于其他订单。</p>
    {selected && <div className="photo-advanced-select">
      <label htmlFor={selectId}>自建预设</label>
      <select id={selectId} value={selected.id} disabled={!!mode} onChange={event => setSelectedId(event.target.value)}>
        {presets.map(preset => <option key={preset.id} value={preset.id}>{preset.name}</option>)}
      </select>
    </div>}
    {!mode && <div className="photo-preset-buttons">
      <Button type="button" density="compact" variant="gray" onClick={() => start('create')}>保存当前调色</Button>
      {selected && <>
        <Button type="button" density="compact" variant="gray" onClick={() => {
          onApply(pasteGlobalEdits(selected.parameters, edit))
          setMessage(`已应用 ${selected.name}`)
        }}>应用预设</Button>
        <Button type="button" density="compact" variant="plain" onClick={() => start('rename')}>重命名</Button>
        <Button type="button" density="compact" variant="plain" onClick={() => start('remove')}>删除预设</Button>
      </>}
    </div>}
    {mode && <form className="photo-preset-form" onSubmit={event => { event.preventDefault(); submit() }}
      onKeyDown={event => { if (event.key === 'Escape') start(undefined) }}>
      {mode === 'remove' ? <p className="photo-editor-note">删除「{editing?.name ?? '所选预设'}」？</p> : <>
        <label htmlFor={inputId}>预设名称</label>
        <input id={inputId} value={name} maxLength={PRESET_NAME_LIMIT} required autoFocus
          onChange={event => { setName(event.target.value); setError('') }}/></>}
      <div className="photo-preset-buttons">
        <Button type="button" density="compact" variant="plain" onClick={() => start(undefined)}>取消</Button>
        <Button type="submit" density="compact" variant={mode === 'remove' ? 'destructive' : 'gray'}>
          {mode === 'remove' ? '确认删除' : '保存预设'}
        </Button>
      </div>
    </form>}
    {error && <p className="photo-editor-note" role="alert">{error}</p>}
    {message && <p className="photo-editor-note" role="status">{message}</p>}
  </div>
}
