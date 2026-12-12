import { Button, Icon } from '@/components/ui'
import type { ImageEdits } from '@/utils/imageEdit'
import type { CurveHistogram } from '@/utils/advancedImagePixels'
import type { PointColorTools } from './PointColorPanel'
import type { BrushTools } from './BrushMaskPanel'
import { EditPanel } from './EditPanel'
import { AdvancedEditPanel } from './AdvancedEditPanel'
import { useEditHistory, type EditHistoryControls } from './useEditHistory'
export function AdjustmentControls({edit,controls,curveHistogram,onCurveToggle,pointTools,brushTools}: {
  edit: ImageEdits; controls: EditHistoryControls; curveHistogram?: CurveHistogram; onCurveToggle?: (open: boolean) => void
  pointTools?: PointColorTools
  brushTools?: BrushTools
}) {
  return <>
    <EditPanel edit={edit} onChange={controls.apply} onGestureStart={controls.begin} onGestureEnd={controls.finish} onControlChange={controls.change}/>
    <AdvancedEditPanel edit={edit} history={controls} curveHistogram={curveHistogram} onCurveToggle={onCurveToggle}
      pointTools={pointTools} brushTools={brushTools}/>
    <section className="photo-editor-controls photo-history-controls" aria-label="历史操作">
      <h2>历史操作</h2>
      <div className="photo-history-buttons">
        <Button density="compact" variant="gray" title={controls.canUndo ? '撤销上一步（Ctrl/⌘ Z）' : '暂无可撤销操作'} leftIcon={<Icon name="undo" />}
          disabled={!controls.canUndo} onClick={controls.undo}>撤销</Button>
        <Button density="compact" variant="gray" title={controls.canRedo ? '重做上一步（Ctrl/⌘ Shift Z）' : '暂无可重做操作'} leftIcon={<Icon name="redo" />}
          disabled={!controls.canRedo} onClick={controls.redo}>重做</Button>
      </div>
    </section>
  </>
}
export function EditorAdjustments({edit,onChange}:{edit:ImageEdits;onChange:(edit:ImageEdits)=>void}) {
  const controls=useEditHistory(edit,onChange)
  return <AdjustmentControls edit={edit} controls={controls}/>
}
