import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { Select } from './Select'
import { DropdownMenu } from './DropdownMenu'

it('selects by keyboard, skips disabled options, and closes on Tab', async () => {
  const change = vi.fn()
  const user = userEvent.setup()
  render(<><Select aria-label="排序" value="a" onChange={change} options={[{value:'a',label:'A'},{value:'b',label:'B',disabled:true},{value:'c',label:'C'}]}/><button>之后</button></>)
  const trigger = screen.getByRole('combobox')
  await user.click(trigger)
  expect(screen.getByRole('listbox').parentElement?.parentElement).toBe(document.body)
  await user.keyboard('{ArrowDown}{Enter}')
  expect(change).toHaveBeenCalledExactlyOnceWith('c')
  expect(trigger).toHaveFocus()
  await user.keyboard('{ArrowDown}{Tab}')
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'之后'})).toHaveFocus()
})

it('moves through enabled menu items, restores focus on Escape, and closes outside', async () => {
  const action=vi.fn(), user=userEvent.setup()
  render(<><DropdownMenu aria-label="操作" items={[{label:'首项',onClick:action},{label:'禁用',disabled:true},'separator',{label:'末项'}]}>更多</DropdownMenu><button>外部</button></>)
  const trigger=screen.getByRole('button',{name:'操作'})
  trigger.focus(); await user.keyboard('{ArrowUp}')
  expect(screen.getByRole('menuitem',{name:'末项'})).toHaveFocus()
  await user.keyboard('{Home}{ArrowDown}')
  expect(screen.getByRole('menuitem',{name:'末项'})).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(trigger).toHaveFocus()
  await user.click(trigger); await user.click(screen.getByRole('button',{name:'外部'}))
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  expect(action).not.toHaveBeenCalled()
})
