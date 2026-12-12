import { beforeEach, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { LandingPage } from './LandingPage'
import '@/test-effects-mocks'
beforeEach(()=>{localStorage.clear()})
it('renders the material homepage with named navigation actions',()=>{
  render(<MemoryRouter><LandingPage/></MemoryRouter>)
  expect(screen.getByRole('main')).toBeInTheDocument()
  expect(screen.getByRole('heading',{level:1})).toHaveTextContent('每一次拍摄')
  expect(screen.getByRole('img',{name:'星象版画主视觉'})).toHaveAttribute('src',expect.stringContaining('black.webp'))
  expect(screen.queryByTitle('人物粒子肖像')).not.toBeInTheDocument()
  expect(screen.getByRole('link',{name:'进入工作台'})).toHaveAttribute('href','/dashboard')
  expect(screen.getByRole('link',{name:'注册账户'})).toHaveAttribute('href','/register')
})

it('uses the existing theme switch and keeps the independent brand artwork',async()=>{
  const {container}=render(<MemoryRouter><LandingPage/></MemoryRouter>)
  const brand=container.querySelector('.material-brand-art img')
  expect(brand).toHaveAttribute('src',expect.stringContaining('Landing.webp'))
  expect(brand).toHaveAttribute('loading','lazy')
  await userEvent.click(screen.getByRole('button',{name:'切换浅色模式'}))
  const light=screen.getByRole('img',{name:'天使雕塑拼贴主视觉'})
  expect(light).toHaveAttribute('src',expect.stringContaining('white.webp'))
  expect(light).toHaveAttribute('width','1217')
  expect(light).toHaveAttribute('height','1293')
  expect(light).toHaveAttribute('fetchpriority','high')
  expect(screen.queryByRole('img',{name:'星象版画主视觉'})).not.toBeInTheDocument()
  expect(container.querySelector('.material-brand-art img')).toBe(brand)
  await userEvent.click(screen.getByRole('button',{name:'切换深色模式'}))
  expect(screen.getByRole('img',{name:'星象版画主视觉'})).toBeInTheDocument()
})

it('initializes the artwork directly from the persisted light theme',()=>{
  localStorage.setItem('lensflow-material-theme','light')
  render(<MemoryRouter><LandingPage/></MemoryRouter>)
  expect(screen.getByRole('img',{name:'天使雕塑拼贴主视觉'})).toBeInTheDocument()
  expect(screen.queryByRole('img',{name:'星象版画主视觉'})).not.toBeInTheDocument()
  expect(screen.getByRole('heading',{level:1})).toHaveTextContent('每一次拍摄，都值得流畅抵达。')
})
