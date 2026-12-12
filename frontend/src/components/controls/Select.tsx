import { useState, useRef, useId } from 'react'
import { createPortal } from 'react-dom'
import { useMaterialTheme } from '@/components/material/MaterialTheme'
import { useControlPopover } from './useControlPopover'

export interface SelectOption { value: string; label: string; disabled?: boolean }
interface SelectProps {
  options: SelectOption[]; value?: string; onChange?: (value: string) => void
  placeholder?: string; disabled?: boolean; 'aria-label'?: string
}
export function Select({ options, value, onChange, placeholder, disabled, 'aria-label': ariaLabel }: SelectProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [highlighted, setHighlighted] = useState(-1)
  const trigger = useRef<HTMLButtonElement>(null)
  const id = useId()
  const { theme } = useMaterialTheme()
  const { anchor, popup, style } = useControlPopover(isOpen, () => setIsOpen(false), 'left', true)
  const selected = options.findIndex(option => option.value === value)
  const enabled = options.map((option, index) => option.disabled ? -1 : index).filter(index => index >= 0)
  const open = () => { setIsOpen(true); setHighlighted(enabled.includes(selected) ? selected : enabled[0] ?? -1) }
  const choose = (index: number) => {
    if (!options[index] || options[index].disabled) return
    onChange?.(options[index].value); setIsOpen(false); trigger.current?.focus()
  }
  return <div ref={anchor} className="lf-select" data-disabled={disabled || undefined}>
    <button ref={trigger} type="button" role="combobox" className="lf-select-trigger" disabled={disabled}
      aria-label={ariaLabel} aria-haspopup="listbox" aria-expanded={isOpen} aria-controls={isOpen ? id : undefined}
      aria-activedescendant={isOpen && highlighted >= 0 ? id + '-' + highlighted : undefined}
      onClick={() => isOpen ? setIsOpen(false) : open()}
      onBlur={event => { if (!popup.current?.contains(event.relatedTarget as Node)) setIsOpen(false) }}
      onKeyDown={event => {
        if (disabled) return
        if (event.key === 'Escape') { event.preventDefault(); setIsOpen(false) }
        else if (event.key === 'Tab') setIsOpen(false)
        else if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); if (isOpen) choose(highlighted); else open() }
        else if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
          event.preventDefault()
          if (!isOpen) { open(); return }
          const current = enabled.indexOf(highlighted)
          const next = event.key === 'Home' ? 0 : event.key === 'End' ? enabled.length - 1 : (current + (event.key === 'ArrowDown' ? 1 : -1) + enabled.length) % enabled.length
          setHighlighted(enabled[next] ?? -1)
          popup.current?.querySelectorAll('[role=option]')[enabled[next]]?.scrollIntoView?.({ block: 'nearest' })
        }
      }}>
      <span className="lf-select-value">{options[selected]?.label || placeholder || '请选择'}</span>
      <span className="lf-select-arrow" aria-hidden="true">{isOpen ? '▴' : '▾'}</span>
    </button>
    {isOpen && createPortal(<div className="lf-material material-portal lf-control-portal" data-theme={theme}>
      <div ref={popup} id={id} className="lf-select-dropdown" role="listbox" aria-label={ariaLabel} style={style}>
        {options.map((option, index) => <div key={option.value} id={id + '-' + index} role="option"
          aria-selected={option.value === value} aria-disabled={option.disabled || undefined} className="lf-select-option"
          data-highlighted={index === highlighted || undefined} data-selected={option.value === value || undefined} data-disabled={option.disabled || undefined}
          onMouseDown={event => event.preventDefault()} onClick={() => choose(index)} onMouseEnter={() => !option.disabled && setHighlighted(index)}>{option.label}</div>)}
      </div>
    </div>, document.body)}
  </div>
}
