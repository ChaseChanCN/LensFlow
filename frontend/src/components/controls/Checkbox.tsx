import { useRef, type ReactNode } from 'react'

interface CheckboxProps {
  checked?: boolean
  indeterminate?: boolean
  onChange?: (checked: boolean) => void
  disabled?: boolean
  label?: ReactNode
  'aria-label'?: string
}

export function Checkbox({ checked, indeterminate, onChange, disabled, label, 'aria-label': ariaLabel }: CheckboxProps) {
  const inputRef = useRef<HTMLInputElement>(null)

  // 设置 indeterminate 状态（只能通过 JavaScript 设置）
  if (inputRef.current) {
    inputRef.current.indeterminate = !!indeterminate
  }

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    onChange?.(e.target.checked)
  }

  return (
    <label className="lf-checkbox" data-disabled={disabled || undefined}>
      <input
        ref={inputRef}
        type="checkbox"
        className="lf-checkbox-input"
        checked={checked}
        onChange={handleChange}
        disabled={disabled}
        aria-label={ariaLabel || (typeof label === 'string' ? label : undefined)}
      />
      <span className="lf-checkbox-box">
        <span className="lf-checkbox-checkmark" aria-hidden="true">
          {indeterminate ? '−' : '✓'}
        </span>
      </span>
      {label && <span className="lf-checkbox-label">{label}</span>}
    </label>
  )
}
