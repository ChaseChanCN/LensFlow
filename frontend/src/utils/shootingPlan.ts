import type { ShootingPlan } from '@/api/studioStorefront'

const money = new Intl.NumberFormat('zh-CN', {
  style: 'currency', currency: 'CNY', minimumFractionDigits: 0, maximumFractionDigits: 2,
})

export function shootingPlanRows(plan?: ShootingPlan | null): [string, string][] {
  if (!plan) return []
  const price = plan.price_fen == null
    ? '按需求报价'
    : money.format(plan.price_fen / 100) + (plan.quote_mode === 'starting_at' ? ' 起' : '')
  const rows: [string, string][] = [
    ['报价方式', price],
    ['拍摄形式', plan.format],
    ['拍摄时长', plan.duration_minutes ? plan.duration_minutes + ' 分钟' : ''],
    ['适合人数', plan.participants],
    ['妆造', plan.makeup],
    ['服装', plan.wardrobe],
    ['精修成片', plan.retouched_count != null ? plan.retouched_count + ' 张' : ''],
    ['交付周期', plan.delivery_days ? '选片确认后 ' + plan.delivery_days + ' 个工作日' : ''],
  ]
  return rows.filter(([, value]) => !!value)
}
