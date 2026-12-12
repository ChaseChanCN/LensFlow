import axios from 'axios'
import { useQuery } from '@tanstack/react-query'
import { getAnalysis, type AnalysisResult } from '@/api/photos'
import { imageErrorMessage } from '@/api/imageEdit'
import { Badge, Button } from '@/components/ui'
import { useAuthStore } from '@/stores/auth'

const suggestions: Record<string, string> = { no_issue: '正常', need_review: '需复核', suggest_exclude: '建议剔除' }
const risks: Record<string, string> = { low: '低风险', medium: '中风险', high: '高风险' }
const decisions: Record<string, string> = { pending: '待定', keep: '保留', exclude: '剔除' }
const metric = (value: number | null, percent = false) => typeof value === 'number' && Number.isFinite(value)
  ? `${(percent ? value * 100 : value).toFixed(1)}${percent ? '%' : ''}` : '—'

export function AnalysisMetrics({ analysis }: { analysis: AnalysisResult }) {
  const noMetrics = [analysis.sharpness_score, analysis.brightness_mean, analysis.highlight_ratio, analysis.shadow_ratio]
    .every(value => typeof value !== 'number' || !Number.isFinite(value))
  return <div className="order-photo-analysis">
    <div className="order-photo-judgment"><strong>AI · {suggestions[analysis.suggestion] ?? analysis.suggestion}</strong>
      {analysis.risk_level === 'low' ? <span className="text-label-muted">低风险</span>
        : <Badge tone={analysis.risk_level === 'high' ? 'error' : 'warning'}>{risks[analysis.risk_level] ?? analysis.risk_level}</Badge>}</div>
    {noMetrics && <p>分析未返回有效指标，需要复核。</p>}
    <dl>
      <div><dt>清晰度</dt><dd>{metric(analysis.sharpness_score)}</dd></div>
      <div><dt>亮度</dt><dd>{metric(analysis.brightness_mean)}</dd></div>
      <div><dt>高光比例</dt><dd>{metric(analysis.highlight_ratio, true)}</dd></div>
      <div><dt>暗部比例</dt><dd>{metric(analysis.shadow_ratio, true)}</dd></div>
    </dl>
    <p>复核：{analysis.reviewed ? decisions[analysis.final_decision] ?? analysis.final_decision : '未复核'}</p>
  </div>
}

export function PhotoAnalysisSummary({ photoId, orderId, analyzing, visible }: {
  photoId: number; orderId: number; analyzing: boolean; visible: boolean
}) {
  const userId = useAuthStore(s => s.user?.id)
  const query = useQuery({
    queryKey: ['analysis', photoId, userId, orderId],
    queryFn: async ({ signal }) => {
      const result = await getAnalysis(photoId, signal)
      if (result.photo_id !== photoId) throw new Error('分析结果与照片不匹配')
      return result
    },
    enabled: visible, retry: false, staleTime: 30000,
    refetchInterval: q => analyzing && visible && !q.state.data && q.state.errorUpdateCount < 10
      && (!q.state.error || (axios.isAxiosError(q.state.error) && q.state.error.response?.status === 404)) ? 3000 : false,
  })
  if (query.data) return <AnalysisMetrics analysis={query.data} />
  if (query.isError) {
    const missing = axios.isAxiosError(query.error) && query.error.response?.status === 404
    return <div className="order-photo-analysis">
      <p role={missing ? 'status' : 'alert'}>{missing ? analyzing ? '等待分析结果 · 订单正在分析' : '等待分析' : `分析结果读取失败：${imageErrorMessage(query.error)}`}</p>
      <Button variant="plain" size="sm" onClick={() => { void query.refetch() }}>重新读取分析</Button>
    </div>
  }
  return <p className="order-photo-analysis" role="status">{visible ? '正在读取分析结果' : '等待读取分析结果'}</p>
}
