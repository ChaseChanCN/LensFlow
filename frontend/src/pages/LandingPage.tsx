import { Link } from 'react-router-dom'
import { PublicShell } from '@/components/material/PublicShell'
import { LandingBrandArtwork, LandingHeroArtwork } from '@/components/material/LandingArtwork'
import { ConsoleIcon } from '@/components/workspace/ConsoleIcon'

const features = [
  { icon: 'team', title: '企业入驻', description: '创建摄影工作室，或申请加入已有团队。', path: '/company/status' },
  { icon: 'calendar', title: '预约管理', description: '查看客户需求、确认拍摄时间并分配摄影师。', path: '/bookings' },
  { icon: 'orders', title: '订单管理', description: '跟进原片上传、客户选片、修图和成片交付。', path: '/orders' },
] as const

export function LandingPage() {
  return <PublicShell><main>
    <section className="material-home-hero">
      <div className="material-home-copy">
      <h1>每一次拍摄，<br/><span>都值得流畅抵达。</span></h1>
      <p>LensFlow 时隙为独立摄影师和小型工作室提供拍摄预约、客户选片和成片交付工具。</p>
      <div className="material-home-actions">
        <Link className="material-public-action" to="/dashboard">进入工作台 <ConsoleIcon name="arrow" size={16} /></Link>
        <Link className="material-public-action is-secondary" to="/register">注册账户</Link>
      </div>
      </div>
      <LandingHeroArtwork />
    </section>
    <section className="material-home-grid" aria-label="业务入口">
      {features.map(feature => <article key={feature.path}>
        <Link className="material-home-card" to={feature.path}>
          <span className="material-home-card-icons"><ConsoleIcon name={feature.icon}/><ConsoleIcon name="arrow" size={16}/></span>
          <h2>{feature.title}</h2><p>{feature.description}</p>
        </Link>
      </article>)}
    </section>
    <LandingBrandArtwork />
  </main></PublicShell>
}
