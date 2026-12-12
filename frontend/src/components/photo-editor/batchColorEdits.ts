import { draftFailure, getPhotoEditDraft, putPhotoEditDraft, type PhotoEditDraft } from '@/api/photoEditDraft'
import { editsKey, pasteGlobalEdits, type ImageEdits } from '@/utils/imageEdit'

export type BatchColorResult =
  | { status: 'applied'; before: PhotoEditDraft; after: PhotoEditDraft }
  | { status: 'unchanged' | 'undone' }
  | { status: 'failed'; message: string }
  | { status: 'undo-failed'; message: string; before: PhotoEditDraft; after: PhotoEditDraft }
export type AppliedBatchColor = Extract<BatchColorResult, { before: PhotoEditDraft }>

function acknowledged(saved: PhotoEditDraft, base: PhotoEditDraft, parameters: ImageEdits) {
  if (saved.revision !== base.revision + 1 || saved.source_sha256 !== base.source_sha256
    || editsKey(saved.parameters) !== editsKey(parameters)) {
    throw new Error('保存回执不匹配，请重新查看目标草稿。')
  }
  return saved
}

function explain(error: unknown) {
  const failure = draftFailure(error)
  if (failure.kind === 'revision-conflict') return '草稿已在另一会话更新，保留了对方的修改。'
  if (failure.kind === 'source-conflict') return '原图指纹已变化，请检查这张照片。'
  return failure.message
}

export async function applyBatchColor(photoId: number, source: ImageEdits, signal: AbortSignal): Promise<BatchColorResult> {
  try {
    const before = await getPhotoEditDraft(photoId, signal)
    const parameters = pasteGlobalEdits(source, before.parameters)
    if (editsKey(parameters) === editsKey(before.parameters)) return { status: 'unchanged' }
    const saved = await putPhotoEditDraft(photoId, {
      parameters, expected_revision: before.revision, expected_source_sha256: before.source_sha256,
    }, signal)
    return { status: 'applied', before, after: acknowledged(saved, before, parameters) }
  } catch (error) {
    return { status: 'failed', message: explain(error) }
  }
}

export async function undoBatchColor(result: AppliedBatchColor, signal: AbortSignal): Promise<BatchColorResult> {
  const { before, after } = result
  try {
    const saved = await putPhotoEditDraft(after.photo_id, {
      parameters: before.parameters, expected_revision: after.revision, expected_source_sha256: after.source_sha256,
    }, signal)
    acknowledged(saved, after, before.parameters)
    return { status: 'undone' }
  } catch (error) {
    const failure = draftFailure(error)
    if (failure.kind === 'error' && !signal.aborted) {
      try {
        const current = await getPhotoEditDraft(after.photo_id, signal)
        if (current.source_sha256 === before.source_sha256
          && editsKey(current.parameters) === editsKey(before.parameters)) return { status: 'undone' }
      } catch { /* Preserve the original failed result when verification is unavailable. */ }
    }
    return { status: 'undo-failed', before, after, message: explain(error) }
  }
}
