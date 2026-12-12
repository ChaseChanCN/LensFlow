import { Link } from 'react-router-dom'
import type { PhotoRendition } from '@/api/photoRenditions'
import { Button } from '@/components/ui'
import { workspaceDate } from '@/utils/orderWorkflow'
import { RenditionThumbnail } from './RenditionThumbnail'
import type { RenditionMediaPool } from './renditionMediaPool'
import { renditionStates } from './renditionLabels'

export function RenditionCard({ row, pool, canDeliver, retrying, retryBusy, onRetry, onOpen }: {
  row: PhotoRendition; pool: RenditionMediaPool; canDeliver: boolean; retrying: boolean; retryBusy: boolean
  onRetry: () => void; onOpen: () => void
}) {
  return <article className="rendition-photo-card" aria-label={`照片 ${row.photo_id} 成品 V${row.version_no}`}>
    <RenditionThumbnail row={row} pool={pool} onOpen={onOpen} />
    <div className="rendition-card-body">
      <div className="rendition-card-heading"><h2>照片 #{row.photo_id}<span>V{row.version_no}</span></h2>
        <span className="rendition-card-state" data-state={row.state}>{renditionStates[row.state]}</span></div>
      <p className="rendition-card-meta"><Link to={`/orders/${row.order_id}`}>订单 #{row.order_id}</Link><span>保存于 {workspaceDate(row.state === 'ready' ? row.updated_at : row.created_at)}</span></p>
      <div className="rendition-card-actions">
        {row.state === 'ready' ? <Button density="compact" variant="tinted" onClick={onOpen}>预览成品</Button>
          : <Button density="compact" variant="gray" disabled={retryBusy} loading={retrying} onClick={onRetry}>重试 / 恢复此版本</Button>}
        <Link to={`/orders/${row.order_id}/photos/${row.photo_id}/edit?from=order`}>继续修图 <span aria-hidden="true">→</span></Link>
      </div>
      {row.failure_code && <p className="rendition-card-error" role="alert">{row.failure_code} · 恢复此版本不改变当前草稿。</p>}
      <details className="rendition-version-details"><summary>版本信息</summary>
        <dl><div><dt>草稿版本</dt><dd>r{row.draft_revision} · 参数 v{row.parameters.schema_version}</dd></div>
          <div><dt>尺寸</dt><dd>{row.width && row.height ? `${row.width} × ${row.height}` : '尚未生成'}</dd></div>
          <div><dt>文件</dt><dd>{row.size_bytes ? `${(row.size_bytes / 1024 / 1024).toFixed(2)} MB` : '尚未生成'} · {row.mime}</dd></div>
          <div><dt>时间</dt><dd>{new Date(row.updated_at).toLocaleString()}</dd></div></dl>
        {row.sha256 && <p>SHA-256：{row.sha256}</p>}
        {canDeliver && row.state === 'ready' && <Link to={`/orders/${row.order_id}/delivery?rendition=${row.id}`}>用于正式交付 →</Link>}
      </details>
    </div>
  </article>
}
