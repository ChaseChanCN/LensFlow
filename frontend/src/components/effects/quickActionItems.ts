export interface QuickActionItem { label: string; path: string; icon: 'orders' | 'booking' }
export const quickActions: readonly QuickActionItem[] = [
  { label: '查看订单', path: '/orders', icon: 'orders' },
  { label: '管理预约', path: '/bookings', icon: 'booking' },
] as const
