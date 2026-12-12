import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { MaterialScope } from './MaterialScope'
import { ThemeToggle } from './ThemeToggle'
import { BrandMark } from './BrandMark'

export function PublicShell({children}: {children: ReactNode}) {
  return <MaterialScope><div className="material-public-shell">
    <header className="material-public-header">
      <Link to="/" className="material-public-brand" aria-label="LensFlow 首页"><BrandMark /> LensFlow</Link>
      <nav aria-label="公共导航"><NavLink to="/login" aria-label="前往登录">登录</NavLink><NavLink to="/register" aria-label="前往注册">注册</NavLink><ThemeToggle /></nav>
    </header>
    {children}
  </div></MaterialScope>
}
