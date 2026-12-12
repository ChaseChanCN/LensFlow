import { useMaterialTheme } from './MaterialTheme'
import darkArtwork from '@/assets/landing/black.webp'
import lightArtwork from '@/assets/landing/white.webp'
import brandArtwork from '@/assets/landing/Landing.webp'
import './landing-artwork.css'

export function LandingHeroArtwork() {
  const { theme } = useMaterialTheme()
  const light = theme === 'light'
  return <div className="material-hero-art" data-art-theme={theme}>
    <img key={theme} src={light ? lightArtwork : darkArtwork}
      alt={light ? '天使雕塑拼贴主视觉' : '星象版画主视觉'}
      width={light ? 1217 : 1122} height={light ? 1293 : 1402}
      loading="eager" fetchPriority="high" decoding="async" draggable={false} />
  </div>
}

export function LandingBrandArtwork() {
  return <figure className="material-brand-art" aria-hidden="true">
    <img src={brandArtwork} alt="" width={1113} height={1414}
      loading="lazy" fetchPriority="low" decoding="async" draggable={false} />
  </figure>
}
