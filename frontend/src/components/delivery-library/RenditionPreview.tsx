import { useEffect, useState } from 'react'
import { renditionContent, type PhotoRendition } from '@/api/photoRenditions'
import { imageErrorMessage } from '@/api/imageEdit'
import { LoadingState } from '@/components/ui'

/** One authenticated full-size preview at a time, shared by library and delivery. */
export function RenditionPreview({ row }: { row: PhotoRendition }) {
  const [state, setState] = useState<{ url?: string; error?: string }>({})
  useEffect(() => {
    const controller = new AbortController()
    let url: string | undefined
    void renditionContent(row.order_id, row.id, controller.signal).then(blob => {
      if (controller.signal.aborted) return
      url = URL.createObjectURL(blob)
      setState({ url })
    }).catch(error => { if (!controller.signal.aborted) setState({ error: imageErrorMessage(error) }) })
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url) }
  }, [row.id, row.order_id])
  return state.error ? <p role="alert">{state.error}</p>
    : state.url ? <img className="rendition-preview" src={state.url} alt={`照片 ${row.photo_id} 成品 V${row.version_no}`}
      onError={() => setState({ error: '成品预览解码失败，请重新打开预览' })} />
      : <LoadingState label="正在读取私有成品" />
}
