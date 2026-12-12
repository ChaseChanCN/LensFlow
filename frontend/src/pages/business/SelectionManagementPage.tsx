import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { Link, useParams } from 'react-router-dom'
import { createSelectionSet, getOrderSelectionSet } from '@/api/selections'
import { getOrder } from '@/api/orders'
import { listPhotos } from '@/api/photos'
import { extractErrorMessage } from '@/api/auth'
import { hasOrderPhotoWriteAccess } from '@/api/business'
import { Layout } from '@/components/Layout'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { Checkbox } from '@/components/controls/Checkbox'
import { Button, EmptyState, ErrorState, LoadingState } from '@/components/ui'
import { useAuthStore } from '@/stores/auth'

export function SelectionManagementPage() {
  const id = useParams().id
  const orderId = Number(id)
  const userId = useAuthStore(state => state.user?.id)
  const business = useBusinessSession()
  const valid = Number.isSafeInteger(orderId) && orderId > 0
  const query = useQuery({ queryKey: ['selection-set', id, userId], queryFn: () => getOrderSelectionSet(orderId), enabled: valid, retry: false })
  const order = useQuery({ queryKey: ['order', id, userId], queryFn: () => getOrder(orderId), enabled: valid, retry: false })
  const missing = isAxiosError(query.error) && query.error.response?.status === 404
  const canPublish = missing && !order.isError && !business.isError && order.data?.id === orderId
    && order.data.status === 'WAITING_REVIEW' && hasOrderPhotoWriteAccess(business.data, order.data)
  return <Layout><div className="workspace-redesign-page">
    <WorkspaceHeader title="客户选片状态" description={valid ? `订单 #${orderId}` : undefined}
      actions={valid && <Link className="workspace-secondary-link" to={`/orders/${orderId}`}>返回订单</Link>} />
    {!valid ? <ErrorState title="订单地址无效" /> : query.isPending ? <LoadingState label="正在加载选片集" /> :
      canPublish ? <PublishSelection key={`${orderId}:${userId}`} orderId={orderId} userId={userId} /> :
      query.isError ? <ErrorState title={missing ? '选片集尚未发布' : '选片集无法读取'} onRetry={() => { void query.refetch(); void order.refetch() }} /> :
      query.data?.order_id === orderId && <section className="space-y-4 rounded-[16px] bg-system-bg p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">{query.data.submitted ? '客户已提交选片' : '等待客户选片'}</h2>
          <Button variant="plain" loading={query.isFetching} onClick={() => { void query.refetch() }}>刷新客户选片状态</Button>
        </div>
        <dl className="grid grid-cols-2 gap-4 text-body-sm"><div><dt className="text-label-muted">选片上限</dt><dd className="font-medium">{query.data.max_select} 张</dd></div><div><dt className="text-label-muted">已发布照片</dt><dd className="font-medium">{query.data.items.length} 张</dd></div></dl>
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">{query.data.items.map(item => <li key={item.id} className="rounded-control bg-system-bg-grouped p-3 text-body-sm">照片 #{item.photo_id}</li>)}</ul>
      </section>}
  </div></Layout>
}

function PublishSelection({ orderId, userId }: { orderId: number; userId?: number }) {
  const client = useQueryClient()
  const [selected, setSelected] = useState<number[]>([])
  const [limit, setLimit] = useState('1')
  const photos = useQuery({ queryKey: ['photos', String(orderId), userId], queryFn: () => listPhotos(orderId) })
  const available = photos.data?.filter(photo => photo.order_id === orderId) ?? []
  const photoIds = selected.filter(id => available.some(photo => photo.id === id))
  const maxSelect = Number(limit)
  const valid = photoIds.length > 0 && photoIds.length <= 10000
    && Number.isInteger(maxSelect) && maxSelect >= 1 && maxSelect <= Math.min(photoIds.length, 100)
  const publish = useMutation({
    mutationFn: () => createSelectionSet(orderId, photoIds, maxSelect),
    onSuccess: (selection) => {
      if (selection.order_id === orderId) client.setQueryData(['selection-set', String(orderId), userId], selection)
      void client.invalidateQueries({ queryKey: ['selection-set', String(orderId)] })
      void client.invalidateQueries({ queryKey: ['order', String(orderId)] })
      void client.invalidateQueries({ queryKey: ['order-timeline', String(orderId)] })
      void client.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: err => {
      if (isAxiosError(err) && err.response?.status === 409) {
        void client.invalidateQueries({ queryKey: ['selection-set', String(orderId)] })
        void client.invalidateQueries({ queryKey: ['order', String(orderId)] })
      }
    },
  })
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (valid && !publish.isPending && !photos.isFetching) publish.mutate()
  }
  if (photos.isPending) return <LoadingState label="正在读取订单照片" />
  if (photos.isError) return <ErrorState title="订单照片无法读取" onRetry={() => { void photos.refetch() }} />
  if (!available.length) return <EmptyState title="当前订单暂无可选照片" />

  return <form className="space-y-4 rounded-card bg-system-bg p-5" onSubmit={submit}>
    <h2 className="text-heading-sm font-semibold">准备选片集</h2>
    <p className="text-label-muted">将已核对的照片发给客户，发布后客户可以开始选片。</p>
    <fieldset className="grid gap-2 sm:grid-cols-2" disabled={publish.isPending}>
      <legend>提供给客户的照片</legend>
      {available.map(photo => <Checkbox key={photo.id} aria-label={`选入 ${photo.filename}`} label={`#${photo.id} ${photo.filename}`}
        checked={selected.includes(photo.id)} onChange={checked => setSelected(previous =>
          checked ? [...previous, photo.id] : previous.filter(id => id !== photo.id))} />)}
    </fieldset>
    <label className="flex flex-wrap items-center gap-2">
      客户最多可选
      <input type="number" min="1" max={Math.max(1, Math.min(photoIds.length, 100))} value={limit}
        onChange={event => setLimit(event.target.value)} disabled={publish.isPending}
        className="w-24 rounded-control border border-separator-opaque bg-system-bg-grouped p-2" />
      张
    </label>
    {publish.isError && <p role="alert">{extractErrorMessage(publish.error)}</p>}
    <Button type="submit" loading={publish.isPending} disabled={!valid || photos.isFetching || publish.isPending}>发布选片集</Button>
  </form>
}
