import client from './client'
import { validateEdits, type ImageEdits } from '@/utils/imageEdit'
export type RenditionState = 'queued' | 'generating' | 'storing' | 'ready' | 'failed'
export interface PhotoRendition {
  id: number; order_id: number; photo_id: number; version_no: number; draft_revision: number
  parameters: ImageEdits; source_sha256: string; state: RenditionState; sha256: string | null
  size_bytes: number | null; width: number | null; height: number | null; mime: string
  failure_code: string | null; created_at: string; updated_at: string
}
export const renditionPending = (value?: PhotoRendition) => !!value && ['queued', 'generating', 'storing'].includes(value.state)
function checked(value: PhotoRendition, orderId?: number, photoId?: number) {
  if (!value || (orderId !== undefined && value.order_id !== orderId) || (photoId !== undefined && value.photo_id !== photoId)
    || ![value.id, value.order_id, value.photo_id, value.version_no, value.draft_revision].every(n => Number.isSafeInteger(n) && n > 0)
    || !['queued', 'generating', 'storing', 'ready', 'failed'].includes(value.state)
    || !/^[a-f0-9]{64}$/.test(value.source_sha256) || value.mime !== 'image/jpeg'
    || [value.created_at, value.updated_at].some(s => !Number.isFinite(Date.parse(s)))
    || (value.state === 'ready' && (!value.sha256 || !/^[a-f0-9]{64}$/.test(value.sha256)
      || ![value.size_bytes, value.width, value.height].every(n => Number.isSafeInteger(n) && Number(n) > 0)))) throw Error('交付库响应身份或状态无效')
  return { ...value, parameters: validateEdits(value.parameters) }
}
export async function saveRendition(orderId: number, photoId: number, body: { request_id: string; expected_revision: number; expected_source_sha256: string }, signal: AbortSignal) {
  const { data } = await client.post(`/api/v1/orders/${orderId}/photos/${photoId}/renditions`, body, { signal })
  return checked(data, orderId, photoId)
}
export async function listRenditions(orderId: number | undefined, signal: AbortSignal, photoId?: number, after?: number, state?: RenditionState) {
  const path = orderId === undefined ? '/api/v1/renditions' : `/api/v1/orders/${orderId}/renditions`
  const { data } = await client.get(path, { signal, params: { limit: 50, ...(photoId ? { photo_id: photoId } : {}), ...(after ? { after } : {}), ...(state ? { state } : {}) } })
  if (!Array.isArray(data)) throw Error('交付库列表无效')
  return data.map(row => checked(row, orderId, photoId))
}
export async function renditionThumbnail(orderId: number, id: number, size: 256 | 512, signal: AbortSignal): Promise<Blob> {
  const { data } = await client.get(`/api/v1/orders/${orderId}/renditions/${id}/thumbnail`, { signal, params: { size }, responseType: 'blob' })
  if (!(data instanceof Blob) || data.type.split(';')[0] !== 'image/jpeg') throw Error('成品缩略图不是有效的 JPEG')
  return data
}
export async function getRendition(orderId: number, id: number, signal: AbortSignal) {
  const { data } = await client.get(`/api/v1/orders/${orderId}/renditions/${id}`, { signal })
  const result = checked(data, orderId)
  if (result.id !== id) throw Error('交付版本身份无效')
  return result
}
export async function renditionContent(orderId: number, id: number, signal: AbortSignal): Promise<Blob> {
  const { data } = await client.get(`/api/v1/orders/${orderId}/renditions/${id}/content`, { signal, responseType: 'blob' })
  if (!(data instanceof Blob) || data.type.split(';')[0] !== 'image/jpeg') throw Error('成品文件不是有效的 JPEG')
  return data
}
export async function retryRendition(row: PhotoRendition): Promise<PhotoRendition> {
  const {data}=await client.post(`/api/v1/orders/${row.order_id}/renditions/${row.id}/retry`,{
    expected_revision:row.draft_revision,expected_source_sha256:row.source_sha256,
  })
  const result=checked(data,row.order_id,row.photo_id)
  if(result.id!==row.id)throw Error('恢复的版本身份无效')
  return result
}
