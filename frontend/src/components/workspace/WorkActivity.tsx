import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { getOrderTimeline, type Order } from '@/api/orders'
import type { DashboardScope } from '@/utils/dashboardTasks'
import { ACTIVITY_LIMIT, activityCalendar, activityIntensity, activityOrders, aggregateActivity, type ActivityView } from '@/utils/workActivity'
import './work-activity.css'

const actionLabels: Record<string, string> = { upload: '上传处理', status_change: '订单状态变更', publish_selection: '发布选片', submit_selection: '客户选片', start_retouch: '开始修图', request_changes: '客户反馈', upload_delivery: '正式交付', archive: '订单归档', confirm: '确认订单', upload_preview: '上传修图预览', confirm_retouch: '客户确认修图' }

export function WorkActivity({ orders, scope, onForbidden, compactExplanation = false }: { orders: Order[]; scope: DashboardScope; onForbidden?: () => void; compactExplanation?: boolean }) {
  return <ActivityContent key={scope.key} orders={orders} scope={scope} onForbidden={onForbidden} compactExplanation={compactExplanation} />
}
function ActivityContent({ orders, scope, onForbidden, compactExplanation = false }: { orders: Order[]; scope: DashboardScope; onForbidden?: () => void; compactExplanation?: boolean }) {
  const [view, setView] = useState<ActivityView>(scope.role === 'staff' ? 'company' : 'mine')
  const [range, setRange] = useState<90 | 365>(365)
  const [today] = useState(() => new Date())
  const [selected, setSelected] = useState<string>()
  const scroll = useRef<HTMLDivElement>(null)
  const calendar = activityCalendar(today, range)
  const eligible = useMemo(() => activityOrders(orders, scope, view), [orders, scope, view])
  const candidates = eligible.slice(0, ACTIVITY_LIMIT)
  const query = useQuery({ queryKey: ['work-activity', scope.key, view, candidates.map(order => order.id + ':' + order.updated_at).join(',')], retry: false, staleTime: 60000, refetchOnWindowFocus: false,
    queryFn: async ({ signal }) => {
      const records: { orderId: number; events: Awaited<ReturnType<typeof getOrderTimeline>> }[] = []
      let next = 0, failures = 0
      async function worker() {
        while (next < candidates.length && !signal.aborted) {
          const order = candidates[next++]
          try {
            const events = await getOrderTimeline(order.id)
            if (!Array.isArray(events)) throw new Error('Invalid timeline')
            if (!signal.aborted) records.push({ orderId: order.id, events })
          } catch (error) {
            if (isAxiosError(error) && error.response?.status === 403) throw error
            failures++
          }
        }
      }
      await Promise.all([worker(), worker()])
      if (signal.aborted) throw new DOMException('Aborted', 'AbortError')
      return { records, failures }
    } })
  const aggregation = aggregateActivity(query.data?.records ?? [], scope, view, calendar.start, calendar.end)
  useEffect(() => { if (isAxiosError(query.error) && query.error.response?.status === 403) onForbidden?.() }, [query.error, onForbidden])
  useEffect(() => {
    if (query.isSuccess && scroll.current && window.matchMedia('(max-width: 600px)').matches) scroll.current.scrollLeft = scroll.current.scrollWidth
  }, [query.isSuccess, view, range])
  const selectedDay = selected ? aggregation.days.get(selected) : undefined
  const complete = query.isSuccess && query.data.failures === 0 && aggregation.invalid === 0
  const description = (date: string) => date + ' · ' + (aggregation.days.get(date)?.total ?? 0) + ' 次已读取订单活动'
  return <section className={'dashboard-panel work-activity' + (range === 90 ? ' is-quarter' : '')} aria-label="工作轨迹">
    <div className="dashboard-section-head"><h2>工作轨迹</h2>
      {scope.role === 'company_admin' ? <div className="activity-switch" role="group" aria-label="活动范围"><button type="button" aria-pressed={view === 'mine'} onClick={() => { setView('mine'); setSelected(undefined) }}>我的活动</button><button type="button" aria-pressed={view === 'company'} onClick={() => { setView('company'); setSelected(undefined) }}>本公司订单活动</button></div> : <span className="dashboard-scope">{view === 'mine' ? '我的活动' : '本公司订单活动 · 只读'}</span>}
    </div>
    <p className="activity-scope">{compactExplanation ? (view === 'mine' ? '本人执行的订单事件 · 含本人历史订单' : '本公司订单事件 · 含客户操作，不含历史未关联订单') : view === 'mine' ? '本人负责的当前公司订单与本人历史（未关联公司）订单，仅计入本人执行的事件。' : '仅当前公司订单的时间线事件，包含客户操作；不含本人历史（未关联公司）订单。'}</p>
    <div className="activity-period-row"><div className="activity-switch" role="group" aria-label="活动时段"><button type="button" aria-pressed={range === 90} onClick={() => { setRange(90); setSelected(undefined) }}>最近90天</button><button type="button" aria-pressed={range === 365} onClick={() => { setRange(365); setSelected(undefined) }}>近一年</button></div><span>上海时区</span></div>
    {query.isPending ? <p role="status">正在读取订单活动记录…</p> : query.isError || (query.data?.failures !== 0 && query.data?.records.length === 0) ? <div role="alert">活动记录读取失败。<button onClick={() => { void query.refetch() }}>重试活动记录</button></div> : <>
      <div className="activity-summary"><strong>{aggregation.days.size}<small>个有记录日期</small></strong><strong>{aggregation.total}<small>条订单时间线事件</small></strong><span>{calendar.start} — {calendar.end}</span></div>
      {(query.data.failures > 0 || aggregation.invalid > 0) && <p className="activity-warning" role="alert">{query.data.failures > 0 ? query.data.failures + ' 个订单记录未读取成功，统计不完整。' : ''}{aggregation.invalid > 0 ? aggregation.invalid + ' 条归属或日期无效的记录已排除。' : ''}<button type="button" onClick={() => { void query.refetch() }}>重试活动记录</button></p>}
      {(!complete || aggregation.total > 0) && <div className="activity-reading"><div className="activity-grid-region"><div ref={scroll} className="activity-calendar-scroll" tabIndex={0} aria-label={(range === 90 ? '最近90天' : '近一年') + '日期网格，可横向滚动'}><div className="activity-months" aria-hidden="true" style={{ gridTemplateColumns: 'repeat(' + calendar.days.length / 7 + ', minmax(9px, 1fr))' }}>{calendar.days.map((day, index) => (day.included && (day.date.endsWith('-01') || day.date === calendar.start)) ? <span key={day.date} style={{ gridColumn: Math.floor(index / 7) + 1 }}>{Number(day.date.slice(5, 7))}月</span> : null)}</div><div className="activity-calendar" style={{ gridTemplateColumns: 'repeat(' + calendar.days.length / 7 + ', minmax(9px, 1fr))' }}>
        {calendar.days.map((day, index) => day.included ? <button key={day.date} type="button" className={'activity-day activity-level-' + activityIntensity(aggregation.days.get(day.date)?.total ?? 0)} aria-label={description(day.date)} title={description(day.date)} tabIndex={selected ? selected === day.date ? 0 : -1 : day.date === calendar.end ? 0 : -1} onFocus={() => setSelected(day.date)} onMouseEnter={() => setSelected(day.date)} onClick={() => setSelected(day.date)} onKeyDown={event => {
          const offsets: Record<string, number> = { ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7, Home: -index, End: calendar.days.length - index - 1 }
          const offset = offsets[event.key]
          if (offset === undefined) return
          event.preventDefault()
          const first = calendar.days.findIndex(date => date.included)
          const last = calendar.days.findLastIndex(date => date.included)
          const target = Math.max(first, Math.min(last, index + offset))
          const date = calendar.days[target].date
          if (calendar.days[target].included) { setSelected(date); event.currentTarget.parentElement?.querySelector<HTMLButtonElement>('[data-date="' + date + '"]')?.focus() }
        }} data-date={day.date} /> : <span key={day.date} className="activity-day is-outside" />)}
      </div></div>
      <div className="activity-calendar-labels"><span>{calendar.start.slice(0, 7)}</span><span>每列一周 · 每行周日至周六</span><span>{calendar.end.slice(0, 7)}</span></div></div>
      <div className="activity-detail" aria-live="polite">{selected ? <><strong>{description(selected)}</strong>{selectedDay && <span>{Object.entries(selectedDay.types).map(([type, count]) => (actionLabels[type] ?? '订单操作（' + type + '）') + ' ' + count + ' 次').join(' · ')}</span>}</> : <span>悬停、点击日期或用方向键查看每日记录。</span>}</div></div>}
      {complete && aggregation.total === 0 && <p className="dashboard-quiet">当前时段的已读取订单时间线中暂无事件。新的订单操作被记录后，会显示在这里。</p>}
      <div className="activity-foot">{compactExplanation ? <details className="activity-explanation"><summary>统计口径 · 已读取 {query.data.records.length}/{eligible.length} 个授权订单</summary><p>最多读取最近 {ACTIVITY_LIMIT} 个订单。{view === 'mine' ? '仅统计本人在本公司及未关联公司历史订单中的操作。' : '统计本公司订单中的成员及客户操作。'} 空白表示已读取的订单时间线中暂无事件。草稿保存、照片编辑、分析完成、成品生成和成员审批未计入。日期按打开页面时的上海时间计算，跨日后可刷新更新。</p></details> : <p>已读取 {query.data.records.length}/{eligible.length} 个授权订单（最多最近 {ACTIVITY_LIMIT} 个）。{eligible.length > ACTIVITY_LIMIT || query.data.failures ? '部分范围。' : ''}{aggregation.total > 0 || !complete ? '空格仅表示此范围内没有已读取事件。' : '此时段暂无已读取事件，日期网格已收起。'}未计入草稿保存、照片编辑、分析完成、成品生成及成员审批。</p>}{(!complete || aggregation.total > 0) && <div className="activity-legend" aria-label="活动次数：0、1、2 至 3、4 至 6、7 次以上"><span>0</span>{[0, 1, 2, 3, 4].map(level => <i key={level} className={'activity-day activity-level-' + level} />)}<span>7+</span></div>}</div>
    </>}
  </section>
}
