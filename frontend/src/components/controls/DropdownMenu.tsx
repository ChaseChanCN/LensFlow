import { useState, useRef, useLayoutEffect, useId, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { useMaterialTheme } from '@/components/material/MaterialTheme'
import { useControlPopover } from './useControlPopover'

export interface DropdownMenuItem {
  label: string
  icon?: string
  shortcut?: string
  disabled?: boolean
  onClick?: () => void
}

interface DropdownMenuProps {
  items: (DropdownMenuItem | 'separator')[]
  children: ReactNode
  align?: 'left' | 'right'
  disabled?: boolean
  'aria-label'?: string
}

export function DropdownMenu({ items, children, align = 'right', disabled, 'aria-label': ariaLabel }: DropdownMenuProps) {
  const [isOpen, setIsOpen] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const menuId = useId()
  const { theme } = useMaterialTheme()
  const { anchor, popup, style } = useControlPopover(isOpen, () => setIsOpen(false), align)
  const focusLast = useRef(false)

  useLayoutEffect(() => {
    if (isOpen && style.visibility === 'visible') {
      const buttons = popup.current?.querySelectorAll<HTMLButtonElement>('[role=menuitem]:not(:disabled)')
      buttons?.[focusLast.current ? buttons.length - 1 : 0]?.focus()
    }
  }, [isOpen, style.visibility, popup])
  const close = () => { setIsOpen(false); trigger.current?.focus() }

  const handleItemClick = (item: DropdownMenuItem) => {
    if (item.disabled) return
    item.onClick?.()
    close()
  }

  return (
    <div ref={anchor} className="lf-dropdown">
      <button
        ref={trigger}
        type="button"
        className="lf-dropdown-trigger"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-label={ariaLabel}
        aria-controls={isOpen ? menuId : undefined}
        onKeyDown={event => {
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); focusLast.current = event.key === 'ArrowUp'; setIsOpen(true) }
        }}
        onClick={() => !disabled && setIsOpen(!isOpen)}
        disabled={disabled}
      >
        {children}
      </button>

      {isOpen && createPortal(<div className="lf-material material-portal lf-control-portal" data-theme={theme}>
        <div
          ref={popup}
          id={menuId}
          className="lf-dropdown-menu"
          role="menu"
          aria-label={ariaLabel}
          style={style}
          onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget as Node) && !anchor.current?.contains(event.relatedTarget as Node)) setIsOpen(false) }}
          onKeyDown={event => {
            const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role=menuitem]:not(:disabled)')]
            const index = buttons.indexOf(document.activeElement as HTMLButtonElement)
            if (event.key === 'Escape') { event.preventDefault(); close() }
            if (event.key === 'Tab') close()
            if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
              event.preventDefault()
              const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 : (index + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length
              buttons[next]?.focus()
            }
          }}
        >
          {items.map((item, index) => {
            if (item === 'separator') {
              return <div key={`separator-${index}`} className="lf-dropdown-separator" role="separator" />
            }

            return (
              <button
                key={item.label}
                type="button"
                role="menuitem"
                tabIndex={-1}
                className="lf-dropdown-item"
                disabled={item.disabled}
                onClick={() => handleItemClick(item)}
              >
                {item.icon && <span className="lf-dropdown-item-icon" aria-hidden="true">{item.icon}</span>}
                <span className="lf-dropdown-item-label">{item.label}</span>
                {item.shortcut && <span className="lf-dropdown-item-shortcut" aria-hidden="true">{item.shortcut}</span>}
              </button>
            )
          })}
        </div></div>, document.body)}
    </div>
  )
}
