import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { uploadPhoto } from '@/api/photos'
import { extractErrorMessage } from '@/api/auth'
import { Button, Icon, ListGroup, ListItem, Spinner } from '@/components/ui'

/** Shared with the upload page: keep its sequential uploads and per-file errors. */
export function PhotoUploadControl({ orderId, header = '选择照片', compact = false }: { orderId: number; header?: string; compact?: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const [error, setError] = useState('')
  const [uploading, setUploading] = useState(false)
  const client = useQueryClient()
  const upload = useMutation({
    mutationFn: (file: File) => uploadPhoto(orderId, file),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['photo-catalog'] })
      void client.invalidateQueries({ queryKey: ['workspace-order-summary'] })
      void client.invalidateQueries({ queryKey: ['photos', String(orderId)] })
      void client.invalidateQueries({ queryKey: ['order', String(orderId)] })
    },
  })
  const select = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files
    if (!files?.length) return
    setError('')
    setUploading(true)
    for (const file of Array.from(files)) {
      if (!/\.jpe?g$/i.test(file.name)) {
        setError(`${file.name} 不是 JPEG 文件，已跳过`)
        continue
      }
      try { await upload.mutateAsync(file) }
      catch (err) { setError(extractErrorMessage(err)) }
    }
    setUploading(false)
    if (input.current) input.current.value = ''
  }
  return <>
    {error && <div role="alert" className="mx-4 mb-2 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">{error}</div>}
    {compact ? <div className="photo-upload-compact"><Button variant="gray" density="compact" disabled={uploading} loading={uploading}
      leftIcon={<Icon name="plus" />} onClick={() => input.current?.click()}>{uploading ? '上传中...' : '点击选择 JPEG 照片'}</Button>
      <span>仅支持 JPEG 格式，单文件不超过 20MB</span></div> : <ListGroup header={header}>
      <ListItem title={uploading ? '上传中...' : '点击选择 JPEG 照片'}
        subtitle="仅支持 JPEG 格式，单文件不超过 20MB"
        disabled={uploading} aria-busy={uploading}
        trailing={uploading ? <Spinner decorative size="sm" /> : undefined}
        onClick={() => input.current?.click()} showChevron isLast />
    </ListGroup>}
    <input ref={input} type="file" aria-label="选择 JPEG 照片" accept="image/jpeg,.jpg,.jpeg"
      multiple onChange={select} disabled={uploading} className="hidden" />
  </>
}
