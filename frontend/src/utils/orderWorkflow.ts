import type { Order } from '@/api/orders'
import { ORDER_STATUS_LABELS } from './orderStatus'

export type WorkflowGroup = 'preparation' | 'processing' | 'delivery' | 'finished'
export interface OrderWorkflow {
  stage: string
  description: string
  action: { label: string; to: string }
  active: boolean
  group: WorkflowGroup
}

/** Navigation guidance only. This never advances the order state machine. */
export function workflowFor(order: Pick<Order, 'id' | 'status' | 'booking_id'>): OrderWorkflow {
  const path = `/orders/${order.id}`
  const stage = ORDER_STATUS_LABELS[order.status] ?? order.status
  const steps: Record<string, Omit<OrderWorkflow, 'stage'>> = {
    PENDING_CONFIRM: { description: '确认预约安排后，开始拍摄工作。', action: { label: '查看预约', to: `/bookings/${order.booking_id}` }, active: true, group: 'preparation' },
    CONFIRMED: { description: '预约已确认，查看拍摄安排并准备开拍。', action: { label: '查看拍摄安排', to: path }, active: true, group: 'preparation' },
    WAITING_SHOOT: { description: '拍摄完成后，将照片上传到这个订单。', action: { label: '查看拍摄安排', to: path }, active: true, group: 'preparation' },
    WAITING_UPLOAD: { description: '上传真实照片，开始初筛与质量分析。', action: { label: '上传照片', to: `${path}/upload` }, active: true, group: 'processing' },
    ANALYZING: { description: '查看照片分析结果，检查需要人工复核的照片。', action: { label: '查看分析', to: `${path}/analysis` }, active: true, group: 'processing' },
    WAITING_REVIEW: { description: '复核分析建议，整理可以交给客户选片的照片。', action: { label: '复核照片', to: `${path}/analysis` }, active: true, group: 'processing' },
    WAITING_SELECTION: { description: '等待客户完成选片，可查看当前订单与照片。', action: { label: '查看选片进度', to: path }, active: true, group: 'processing' },
    WAITING_RETOUCH: { description: '查看客户选定的照片和修图任务。', action: { label: '查看修图任务', to: `${path}/retouch` }, active: true, group: 'processing' },
    RETOUCHING: { description: '继续处理照片，查看修图版本和客户反馈。', action: { label: '继续修图协作', to: `${path}/retouch` }, active: true, group: 'processing' },
    WAITING_CLIENT_CONFIRM: { description: '预览已提交，等待客户确认或提出反馈。', action: { label: '查看修图反馈', to: `${path}/retouch` }, active: true, group: 'processing' },
    WAITING_DELIVERY: { description: '检查最终成品，再进入正式交付确认。', action: { label: '准备正式交付', to: `${path}/delivery` }, active: true, group: 'delivery' },
    DELIVERED: { description: '成品已正式交付，可查看交付记录。', action: { label: '查看交付', to: `${path}/delivery` }, active: false, group: 'finished' },
    ARCHIVED: { description: '订单已归档，照片与交付记录仍可查看。', action: { label: '查看订单记录', to: path }, active: false, group: 'finished' },
    CANCELLED: { description: '订单已取消，可查看原有记录。', action: { label: '查看订单记录', to: path }, active: false, group: 'finished' },
  }
  return { stage, ...(steps[order.status] ?? { description: '查看订单详情，确认当前工作进度。', action: { label: '查看订单', to: path }, active: true, group: 'processing' }) }
}

export function orderActivityTime(order: Pick<Order, 'updated_at' | 'created_at'>): number {
  return Date.parse(order.updated_at) || Date.parse(order.created_at) || 0
}

export function workspaceDate(value: string): string {
  const date = new Date(value)
  return Number.isFinite(date.getTime()) ? date.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric' }) : '时间未记录'
}
