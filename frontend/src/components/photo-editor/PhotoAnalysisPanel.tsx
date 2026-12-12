import { PhotoAnalysisSummary } from '@/components/order-photos/PhotoAnalysisSummary'
import './photo-analysis-panel.css'

/** The editor's asset lookup must establish order membership before an analysis read. */
export function PhotoAnalysisPanel({ photoId, orderId, metadataReady }: {
  photoId: number; orderId: number; metadataReady: boolean
}) {
  return <details className="workbench-analysis-panel" open>
    <summary><span>原图分析</span><span>照片 #{photoId}</span></summary>
    <p className="workbench-analysis-note">基于上传原图，不随修图参数重新分析。人工复核状态以服务端记录为准。</p>
    <section aria-label={`照片 #${photoId} 原图分析`}>
      {metadataReady
        ? <PhotoAnalysisSummary photoId={photoId} orderId={orderId} analyzing={false} visible />
        : <p role="status">核对当前订单照片后读取分析。</p>}
    </section>
  </details>
}
