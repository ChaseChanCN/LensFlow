// Orders Page Enhancement - Add Photo Thumbnails
// Location: src/pages/photographer/OrdersPage.tsx

import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { listOrders, type Order } from '@/api/orders'
import { Layout } from '@/components/Layout'
import { LargeTitle, ListGroup, ListItem, StatusBadge, EmptyState, Spinner } from '@/components/ui'

const STATUS_MAP: Record<string, string> = {
  PENDING_CONFIRM: 'pending', CONFIRMED: 'confirmed', WAITING_SHOOT: 'confirmed',
  WAITING_UPLOAD: 'confirmed', ANALYZING: 'analyzing', WAITING_REVIEW: 'analyzing',
  WAITING_SELECTION: 'confirmed', WAITING_RETOUCH: 'retouching', RETOUCHING: 'retouching',
  WAITING_CLIENT_CONFIRM: 'retouching', WAITING_DELIVERY: 'confirmed',
  DELIVERED: 'delivered', ARCHIVED: 'completed', CANCELLED: 'cancelled',
}

const STATUS_LABELS: Record<string, string> = {
  PENDING_CONFIRM: '待确认', CONFIRMED: '已确认', WAITING_SHOOT: '待拍摄',
  WAITING_UPLOAD: '待上传', ANALYZING: '分析中', WAITING_REVIEW: '待复核',
  WAITING_SELECTION: '待选片', WAITING_RETOUCH: '待修图', RETOUCHING: '修图中',
  WAITING_CLIENT_CONFIRM: '待客户确认', WAITING_DELIVERY: '待交付',
  DELIVERED: '已交付', ARCHIVED: '已归档', CANCELLED: '已取消',
}

// ENHANCEMENT: Extended Order type with cover photo
interface OrderWithPhoto extends Order {
  cover_photo_thumbnail_url?: string
  photo_count?: number
}

export function OrdersPage() {
  const navigate = useNavigate()
  const { data: orders, isLoading, isError, refetch } = useQuery({
    queryKey: ['orders'],
    queryFn: listOrders,
  })

  return (
    <Layout title="LensFlow" appearance="material">
      <div className="material-page-heading">
        <p className="material-eyeline">YOUR PROJECTS</p>
        <LargeTitle title="订单" subtitle="管理您的摄影项目" />
        <span className="material-page-index" aria-hidden="true">ORDERS / 02</span>
      </div>

      {isLoading && <div className="flex justify-center p-6"><Spinner label="正在加载订单" /></div>}

      {isError && (
        <div role="alert" className="mx-4 rounded-card bg-error-bg">
          <EmptyState
            title="订单加载失败"
            description="请稍后重试。"
            action={{ label: '重试', onClick: () => { void refetch() } }}
          />
        </div>
      )}

      {orders && orders.length === 0 && (
        <div className="mx-4">
          <ListGroup>
            <EmptyState
              title="暂无订单"
              description="预约确认后，摄影订单会显示在这里。"
            />
          </ListGroup>
        </div>
      )}

      {orders && orders.length > 0 && (
        <div className="mx-4">
          <ListGroup>
            {orders.map((order: OrderWithPhoto, i) => (
              <ListItem
                key={order.id}
                leading={
                  order.cover_photo_thumbnail_url ? (
                    // ENHANCEMENT: Show cover photo when available
                    <div className="relative w-14 h-14 flex-shrink-0 rounded-sm overflow-hidden bg-system-fill">
                      <img
                        src={order.cover_photo_thumbnail_url}
                        alt=""
                        className="w-full h-full object-cover"
                      />
                      <div className="absolute bottom-0 right-0 m-1">
                        <StatusBadge status={STATUS_MAP[order.status] || 'neutral'} size="sm" />
                      </div>
                    </div>
                  ) : (
                    // Fallback to status badge only
                    <StatusBadge status={STATUS_MAP[order.status] || 'neutral'} />
                  )
                }
                title={
                  <span className="flex items-center gap-2">
                    <span>订单 #{order.id}</span>
                    {order.photo_count && (
                      <span className="text-body-sm text-label-tertiary">
                        {order.photo_count} 张
                      </span>
                    )}
                  </span>
                }
                subtitle={STATUS_LABELS[order.status] || order.status}
                trailing={
                  <span className="text-body-sm text-label-secondary">
                    {new Date(order.created_at).toLocaleDateString()}
                  </span>
                }
                onClick={() => navigate(`/orders/${order.id}`)}
                showChevron
                isLast={i === orders.length - 1}
              />
            ))}
          </ListGroup>
        </div>
      )}
    </Layout>
  )
}
