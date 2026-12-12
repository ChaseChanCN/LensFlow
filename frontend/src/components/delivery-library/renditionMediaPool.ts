import { renditionThumbnail, type PhotoRendition } from '@/api/photoRenditions'
import { ThumbnailPool } from '@/components/photo-library/ThumbnailPool'

/** Same bounded/LRU media lifetime as the source library; IDs here are rendition IDs. */
export class RenditionMediaPool {
  private orders = new Map<number, number>()
  readonly images: ThumbnailPool
  constructor(authenticated: boolean) {
    this.images = new ThumbnailPool(authenticated, 2, (id, size, signal) => {
      const order = this.orders.get(id)
      if (!order || size === 128) return Promise.reject(Error('成品身份无效'))
      return renditionThumbnail(order, id, size, signal)
    })
  }
  subscribe = (row: Pick<PhotoRendition, 'id' | 'order_id'>, listener: () => void) => {
    this.orders.set(row.id, row.order_id)
    return this.images.subscribe(row.id, 512, listener)
  }
  activate = () => this.images.activate()
  dispose = () => { this.images.dispose(); this.orders.clear() }
}

