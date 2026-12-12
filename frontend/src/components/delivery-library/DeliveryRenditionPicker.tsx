import { useEffect, useRef, useState } from 'react'
import { useInfiniteQuery, useMutation, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { getRendition, listRenditions, renditionContent, type PhotoRendition } from '@/api/photoRenditions'
import { uploadDelivery } from '@/api/deliveries'
import { imageErrorMessage } from '@/api/imageEdit'
import { Button, EmptyState, ErrorState, LoadingState, Modal } from '@/components/ui'
import { useAuthStore } from '@/stores/auth'
import { RenditionPreview } from './RenditionPreview'

/** Mounted only by the existing delivery page in WAITING_DELIVERY.
 * A selection never publishes: the explicit confirmation uses uploadDelivery,
 * whose existing backend performs the authoritative ownership/state checks.
 */
export function DeliveryRenditionPicker({ orderId, onDelivered }: { orderId: number; onDelivered: () => void }) {
  const userId = useAuthStore(state => state.user?.id)
  const [params] = useSearchParams()
  const requested = Number(params.get('rendition'))
  const [selection, setSelection] = useState<number>()
  const [preview, setPreview] = useState<number>()
  const [confirm, setConfirm] = useState<PhotoRendition>()
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  const query = useInfiniteQuery({ queryKey: ['delivery-renditions', userId, orderId],
    queryFn: ({ pageParam, signal }) => listRenditions(orderId, signal, undefined, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: page => page.length === 50 ? page.at(-1)?.id : undefined, retry: false })
  const initial = useQuery({ queryKey: ['delivery-rendition-selection', userId, orderId, requested],
    queryFn: ({ signal }) => getRendition(orderId, requested, signal),
    enabled: Number.isSafeInteger(requested) && requested > 0, retry: false })
  const loaded = query.data?.pages.flat().filter(row => row.state === 'ready') ?? []
  const rows = initial.data?.state === 'ready' && !loaded.some(row => row.id === initial.data!.id) ? [initial.data, ...loaded] : loaded
  const selected = rows.find(row => row.id === (selection ?? initial.data?.id))
  const mutation = useMutation({ mutationFn: async (row: PhotoRendition) => {
    if (row.order_id !== orderId || row.state !== 'ready') throw new Error('交付成品身份或状态无效')
    const owned = new AbortController()
    controller.current = owned
    try {
      const blob = await renditionContent(orderId, row.id, owned.signal)
      if (owned.signal.aborted) throw new DOMException('Aborted', 'AbortError')
      if (blob.size !== row.size_bytes || blob.size > 100 * 1024 * 1024) throw new Error('成品大小无效或超过正式交付的100MB限制')
      return await uploadDelivery(orderId, new File([blob], `photo-${row.photo_id}-v${row.version_no}.jpg`, { type: 'image/jpeg' }))
    } finally { controller.current = null }
  }, onSuccess: () => { setConfirm(undefined); onDelivered() } })
  return <section className="delivery-rendition-picker" aria-label="从交付库选择成品">
    <h2>从交付库选择成品</h2>
    <p>选择已保存的版本，确认后通过现有流程正式交付客户。</p>
    {initial.isError && <p role="alert">指定成品不可用：{imageErrorMessage(initial.error)}</p>}
    {query.isPending ? <LoadingState label="正在读取已保存成品" />
      : query.isError ? <ErrorState title={imageErrorMessage(query.error)} onRetry={() => { void query.refetch() }} />
        : !rows.length ? <EmptyState title="还没有已保存成品" description="先在修图工作台保存成品，再回到这里选择。" />
          : <fieldset disabled={mutation.isPending}><legend className="sr-only">选择正式交付版本</legend>
            {rows.map(row => <div key={row.id}>
              <div className="delivery-rendition-row"><label><input type="radio" name="delivery-rendition" value={row.id}
                checked={selected?.id === row.id} onChange={() => setSelection(row.id)} />照片 #{row.photo_id} · V{row.version_no}
                <span className="text-label-muted">{row.width}×{row.height}</span></label>
                <Button variant="plain" size="sm" onClick={() => setPreview(preview === row.id ? undefined : row.id)}>{preview === row.id ? '收起预览' : '预览成品'}</Button></div>
              {preview === row.id && <RenditionPreview key={row.id} row={row} />}
            </div>)}
            <Button className="mt-4" variant="tinted" disabled={!selected || mutation.isPending}
              onClick={() => { mutation.reset(); setConfirm(selected) }}>使用所选成品</Button>
          </fieldset>}
    {query.hasNextPage && <Button variant="plain" loading={query.isFetchingNextPage} onClick={() => { void query.fetchNextPage() }}>加载更多成品</Button>}
    {query.isFetchNextPageError && <p role="alert">更多成品读取失败，可重试。</p>}
    <Link className="workspace-text-action" to={`/orders/${orderId}/delivery-library`}>查看此订单交付库 →</Link>
    <Modal isOpen={!!confirm} title="确认正式交付" onClose={() => { if (!mutation.isPending) setConfirm(undefined) }}
      closeOnEsc={!mutation.isPending} closeOnBackdrop={!mutation.isPending}
      footer={<><Button variant="plain" disabled={mutation.isPending} onClick={() => setConfirm(undefined)}>取消</Button>
        <Button loading={mutation.isPending} disabled={mutation.isPending} onClick={() => { if (confirm && !mutation.isPending) mutation.mutate(confirm) }}>确认交付客户</Button></>}>
      <p>将照片 #{confirm?.photo_id} 的 V{confirm?.version_no} 作为订单 #{orderId} 的正式交付文件。成功后订单进入“已交付”，客户可访问该文件。</p>
      {mutation.isError && <p role="alert">{imageErrorMessage(mutation.error)}</p>}
    </Modal>
  </section>
}
