import { useId, useLayoutEffect, useRef } from 'react'
import { Button } from '@/components/ui'
import { BRUSH_LIMITS, type BrushGroup, type BrushSettings, type BrushStroke } from '@/utils/advancedImageEdits'
import { brushPointBudget, newBrushGroup } from '@/utils/brushMask'
import { AdjustmentSlider } from './AdjustmentSlider'
import type { EditHistoryControls } from './useEditHistory'

export type BrushTools = {
  settings: BrushSettings; configure: (settings: BrushSettings) => void; active: boolean
  selected?: BrushGroup
  select: (id: string) => void
  reviewing: boolean
  review: (visible: boolean) => void
  start: (id: string, commit: (stroke: BrushStroke) => void) => void; stop: () => void
}

export function BrushMaskPanel({ groups, tools, history, change }: {
  groups: readonly BrushGroup[]; tools: BrushTools; history: EditHistoryControls
  change: (groups: readonly BrushGroup[], control?: string) => void
}) {
  const { settings, configure, active, selected, select, reviewing, review, start, stop } = tools
  const nameInput = useId()
  const budget = brushPointBudget(groups)
  const commit = useRef<(id: string, stroke: BrushStroke) => void>(() => {})
  useLayoutEffect(() => {
    commit.current = (id, stroke) => {
      const group = groups.find(item => item.id === id)
      if (!group?.enabled || stroke.points.length > budget || (stroke.mode === 'erase' && !group.strokes.length)) return
      change(groups.map(item => item.id === id ? { ...group, strokes: [...group.strokes, stroke] } : item))
    }
    return () => { commit.current = () => {} }
  }, [groups, budget, change])

  const update = (group: BrushGroup, control?: string) => {
    change(groups.map(item => item.id === group.id ? group : item), control)
  }
  const startDrawing = (id: string) => start(id, stroke => commit.current(id, stroke))

  return <>
    {groups.length > 0 && <ul className="photo-brush-groups" aria-label="画笔选区">
      {groups.map(group => <li key={group.id} data-brush-group={group.id}>
        <Button className="photo-brush-group" type="button" density="compact" variant="plain"
          aria-pressed={selected?.id === group.id} onClick={() => select(group.id)} title={group.name}>
          <span>{group.name}</span>
        </Button>
        <Button type="button" density="compact" variant="plain"
          aria-label={`${group.enabled ? '隐藏' : '显示'} ${group.name}`} onClick={() => {
            if (selected?.id === group.id) stop()
            update({ ...group, enabled: !group.enabled })
          }}>{group.enabled ? '隐藏' : '显示'}</Button>
      </li>)}
    </ul>}
    <Button className="photo-brush-add" type="button" density="compact" variant="gray"
      disabled={groups.length >= BRUSH_LIMITS.groups || !budget} onClick={() => {
        const group = newBrushGroup(groups)
        change([...groups, group])
        select(group.id)
        startDrawing(group.id)
      }}>新增画笔选区</Button>
    {groups.length >= BRUSH_LIMITS.groups && <p className="photo-editor-note">每张照片最多 8 个画笔选区。</p>}
    {!selected && <p className="photo-editor-note">新增选区后，在照片上涂抹要调整的区域。</p>}
    {selected && <>
      <div className="photo-brush-name">
        <label htmlFor={nameInput}>选区名称</label>
        <input id={nameInput} key={JSON.stringify([selected.id, selected.name])} defaultValue={selected.name}
          maxLength={BRUSH_LIMITS.name} onBlur={event => {
            const name = event.currentTarget.value.trim()
            if (name && name !== selected.name) update({ ...selected, name })
            else event.currentTarget.value = selected.name
          }} onKeyDown={event => {
            if (event.nativeEvent.isComposing || (event.key !== 'Enter' && event.key !== 'Escape')) return
            event.preventDefault()
            event.stopPropagation()
            if (event.key === 'Escape') event.currentTarget.value = selected.name
            event.currentTarget.blur()
          }}/>
      </div>
      <div className="photo-point-actions">
        <Button type="button" density="compact" variant="gray" disabled={active || (!reviewing && !selected.strokes.length)}
          aria-pressed={reviewing} onClick={() => review(!reviewing)}>查看选区</Button>
        <Button type="button" density="compact" variant="gray" onClick={() => {
          stop()
          change(groups.filter(group => group.id !== selected.id))
        }}>删除选区</Button>
      </div>
      <div className="photo-point-actions" role="group" aria-label="画笔模式">
        <Button type="button" density="compact" variant="gray" aria-pressed={settings.mode === 'paint'}
          onClick={() => configure({ ...settings, mode: 'paint' })}>涂抹</Button>
        <Button type="button" density="compact" variant="gray" aria-pressed={settings.mode === 'erase'} disabled={!selected.strokes.length}
          onClick={() => configure({ ...settings, mode: 'erase' })}>擦除</Button>
      </div>
      <AdjustmentSlider control="brush_size" label="笔刷大小" value={settings.size} min={1} max={BRUSH_LIMITS.size} unit="%"
        onChange={size => configure({ ...settings, size })}/>
      <AdjustmentSlider control="brush_feather" label="笔刷羽化" value={settings.feather} min={5} max={100} unit="%"
        onChange={feather => configure({ ...settings, feather })}/>
      <AdjustmentSlider control="brush_flow" label="笔刷流量" value={settings.flow} min={1} max={100} unit="%"
        onChange={flow => configure({ ...settings, flow })}/>
      {settings.mode === 'paint' && <AdjustmentSlider control="brush_density" label="笔刷密度"
        value={settings.density} min={1} max={100} unit="%" description="重复涂抹时可达到的覆盖上限"
        onChange={density => configure({ ...settings, density })}/>}
      {settings.mode === 'paint' && <>
        <Button type="button" density="compact" variant={settings.autoMask ? 'tinted' : 'gray'}
          aria-pressed={settings.autoMask} onClick={() => configure({ ...settings, autoMask: !settings.autoMask })}>
          自动蒙版
        </Button>
        {settings.autoMask && <AdjustmentSlider control="brush_auto_tolerance" label="颜色容差"
          value={settings.tolerance} min={1} max={100} unit="%" description="控制下一笔与落笔处颜色相近的范围"
          onChange={tolerance => configure({ ...settings, tolerance })}/>}
      </>}
      <Button type="button" density="compact" variant={active ? 'tinted' : 'gray'} disabled={!active && (!budget || !selected.enabled)}
        onClick={active ? stop : () => startDrawing(selected.id)}>{active ? '完成绘制' : '开始绘制'}</Button>
      <p className="photo-editor-note">{budget
        ? selected.strokes.length ? `已记录 ${selected.strokes.length} 笔 · 可逐笔撤销` : '在照片上涂抹，再调整选区的曝光和色温。'
        : '已达到笔迹上限，可撤销笔划或删除选区。'}</p>
      <AdjustmentSlider control={`brush_amount_${selected.id}`} label="选区总量" value={selected.amount}
        min={0} max={100} unit="%" description="按百分比缩放这一组选区的曝光和色温"
        onChange={amount => update({ ...selected, amount }, `brush_amount_${selected.id}`)}
        onBegin={history.begin} onEnd={history.finish}/>
      <AdjustmentSlider control={`brush_exposure_${selected.id}`} label="画笔曝光" value={selected.exposure_ev} min={-2} max={2} step={0.05} unit="EV"
        onChange={exposure_ev => update({ ...selected, exposure_ev }, `brush_exposure_${selected.id}`)} onBegin={history.begin} onEnd={history.finish}/>
      <AdjustmentSlider control={`brush_temperature_${selected.id}`} label="画笔色温" value={selected.temperature} min={-100} max={100}
        onChange={temperature => update({ ...selected, temperature }, `brush_temperature_${selected.id}`)} onBegin={history.begin} onEnd={history.finish}/>
    </>}
  </>
}
