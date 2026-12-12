import { type ReactNode } from 'react'

interface RadioProps {
  checked?: boolean
  onChange?: (checked: boolean) => void
  disabled?: boolean
  label?: ReactNode
  name?: string
  value?: string
  'aria-label'?: string
}

export function Radio({ checked, onChange, disabled, label, name, value, 'aria-label': ariaLabel }: RadioProps) {
  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    onChange?.(e.target.checked)
  }

  return (
    <label className="lf-radio" data-disabled={disabled || undefined}>
      <input
        type="radio"
        className="lf-radio-input"
        checked={checked}
        onChange={handleChange}
        disabled={disabled}
        name={name}
        value={value}
        aria-label={ariaLabel || (typeof label === 'string' ? label : undefined)}
      />
      <span className="lf-radio-circle">
        <span className="lf-radio-dot" aria-hidden="true" />
      </span>
      {label && <span className="lf-radio-label">{label}</span>}
    </label>
  )
}

interface RadioGroupProps {
  children: ReactNode
  inline?: boolean
  'aria-label'?: string
}

export function RadioGroup({ children, inline, 'aria-label': ariaLabel }: RadioGroupProps) {
  return (
    <div
      role="radiogroup"
      className="lf-radio-group"
      data-inline={inline || undefined}
      aria-label={ariaLabel}
    >
      {children}
    </div>
  )
}
