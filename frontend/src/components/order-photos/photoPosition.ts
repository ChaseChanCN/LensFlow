/** Number only the loaded catalog. A deep-linked item outside it keeps its ID. */
export function photoPosition(ids: readonly number[], id: number, hasMore: boolean) {
  const index = ids.indexOf(id)
  return index < 0 ? `#${id}` : catalogPosition(index, ids.length, hasMore)
}
export function catalogPosition(index: number, total: number, hasMore: boolean) {
  return `${String(index + 1).padStart(2, '0')} / ${String(total).padStart(2, '0')}${hasMore ? '+' : ''}`
}
