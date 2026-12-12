import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { PhotoAsset } from '@/api/photoCatalog'
import { useThumbnail } from '@/components/photo-library/useThumbnail'
import type { DashboardTask } from '@/utils/dashboardTasks'
import { orderBusinessPath, rememberOrderContext, withBusinessReturn } from '@/utils/businessNavigation'
import type { useWorkspaceMedia } from './useWorkspaceMedia'
import { ConsoleIcon } from './ConsoleIcon'
type Media = ReturnType<typeof useWorkspaceMedia>
export type R3Project = { task: DashboardTask; photo: PhotoAsset }
export function R3FeaturedProject({ project, media, returnTo }: { project: R3Project; media: Media; returnTo: string }) {
  const { task, photo } = project
  const image = useThumbnail(media.pool, photo.id, 512)
  const [failed, setFailed] = useState<string>()
  const target = orderBusinessPath(task.order.id, '/orders/' + task.order.id + '/photos/' + photo.id + '/edit?from=order', returnTo)
  return <section className="r3-project" aria-label="继续创作">
    <div className="r3-project-photo">{image.url && failed !== image.url ? <img src={image.url} alt={'订单 #' + task.order.id + ' 的封面照片'} onError={() => setFailed(image.url)} /> : <div className="r3-photo-unavailable"><ConsoleIcon name="image" size={24} /><span>{image.status === 'error' || failed ? '封面暂不可用' : '正在加载封面'}</span>{(image.status === 'error' || failed) && <button type="button" onClick={() => { setFailed(undefined); media.pool.retry(photo.id, 512, true) }}>重试封面</button>}</div>}</div>
    <div className="r3-project-copy">
      <h2>继续修图</h2>
      <div><h3>订单 #{task.order.id}</h3><p>{task.stage}{task.source === 'legacy' ? ' · 本人历史' : ''}</p></div>
      <Link className="r3-primary-link" to={target} onClick={() => rememberOrderContext(task.order.id, withBusinessReturn('/orders/' + task.order.id, returnTo))}>进入修图工作台 <ConsoleIcon name="arrow" size={16} /></Link>
    </div>
  </section>
}
