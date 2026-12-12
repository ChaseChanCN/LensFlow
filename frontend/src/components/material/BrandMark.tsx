import navigationLogo from '@/assets/brand/logo-nav.webp'
import './brand-mark.css'

/** Decorative mark beside the readable LensFlow name; the whole artwork is contained. */
export function BrandMark({ compact = false }: { compact?: boolean }) {
  return <img className={'lensflow-brand-mark' + (compact ? ' is-compact' : '')}
    src={navigationLogo} alt="" aria-hidden="true" width={40} height={40}
    decoding="async" draggable={false} />
}
