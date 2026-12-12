import { useEffect, useMemo } from 'react'
import { RenditionMediaPool } from './renditionMediaPool'

export function useRenditionMediaPool(scope: string, authenticated: boolean) {
  const pool = useMemo(() => { void scope; return new RenditionMediaPool(authenticated) }, [scope, authenticated])
  useEffect(() => { pool.activate(); return () => pool.dispose() }, [pool])
  return pool
}

