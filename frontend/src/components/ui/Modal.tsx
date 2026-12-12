import { createContext, useContext, useEffect, useId, useRef, useState, type ReactNode, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { isTopModal, mountModal } from './modalManager'
import { useMaterialTheme } from '@/components/material/MaterialTheme'

const ModalDepth = createContext(0)
export interface ModalProps {
  isOpen: boolean
  onClose: () => void
  title?: string
  children: ReactNode
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg'
  closeOnBackdrop?: boolean
  closeOnEsc?: boolean
  ariaLabel?: string
  ariaDescribedBy?: string
  role?: 'dialog' | 'alertdialog'
  initialFocusRef?: RefObject<HTMLElement | null>
}
const SIZES = { sm: 'max-w-sm', md: 'max-w-lg', lg: 'max-w-content-md' }

export function Modal({ isOpen, onClose, title, children, footer, size = 'md', closeOnBackdrop = true, closeOnEsc = true, ariaLabel = '对话框', ariaDescribedBy, role = 'dialog', initialFocusRef }: ModalProps) {
  const {theme} = useMaterialTheme()
  const depth = useContext(ModalDepth)
  const titleId = useId()
  const root = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const content = useRef<HTMLDivElement>(null)
  const [scrollable, setScrollable] = useState(false)
  const options = useRef({ onClose, closeOnEsc, initialFocusRef })
  useEffect(() => { options.current = { onClose, closeOnEsc, initialFocusRef } }, [onClose, closeOnEsc, initialFocusRef])
  useEffect(() => {
    if (!isOpen || !root.current || !panel.current) return
    return mountModal({ root: root.current, panel: panel.current, depth, options: () => ({ onClose: options.current.onClose, closeOnEsc: options.current.closeOnEsc, initialFocus: options.current.initialFocusRef?.current }) })
  }, [isOpen, depth])
  useEffect(() => {
    const node = content.current
    if (!isOpen || !node || typeof ResizeObserver === 'undefined') return
    // Only overflowing content becomes a Tab stop. Small dialogs retain their
    // existing focus order; long dialogs remain keyboard-scrollable without bars.
    const observer = new ResizeObserver(() => setScrollable(node.scrollHeight > node.clientHeight + 1))
    observer.observe(node)
    return () => observer.disconnect()
  }, [isOpen])
  if (!isOpen || typeof document === 'undefined') return null
  return createPortal(
    <ModalDepth.Provider value={depth + 1}>
      <div ref={root} data-modal-root="" data-theme={theme} className="lf-material material-portal fixed inset-0 flex items-center justify-center overflow-y-auto bg-brand-darkroom-overlay p-4" style={{ zIndex: 'var(--z-modal-backdrop)' }}
        onClick={(event) => { if (event.target === event.currentTarget && closeOnBackdrop && root.current && isTopModal(root.current)) onClose() }}>
        <div ref={panel} role={role} aria-modal="true" aria-labelledby={title ? titleId : undefined} aria-label={title ? undefined : ariaLabel} aria-describedby={ariaDescribedBy} tabIndex={-1}
          className={`flex max-h-[calc(100dvh-2rem)] w-full flex-col rounded-sheet bg-surface-primary text-label shadow-[var(--shadow-modal)] focus-visible:outline-2 focus-visible:outline-action-primary-strong ${SIZES[size]}`}>
          <header className="flex shrink-0 items-center justify-between gap-4 border-b border-separator-opaque p-4">
            {title ? <h2 id={titleId} title={title} className="min-w-0 truncate text-heading-sm font-semibold">{title}</h2> : <span />}
            <button type="button" aria-label="关闭对话框" onClick={onClose} className="grid size-11 shrink-0 place-items-center rounded-full text-label-muted hover:bg-system-fill focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-action-primary-strong">
              <svg className="h-5 w-5" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="m6 6 12 12M18 6 6 18" /></svg>
            </button>
          </header>
          <div ref={content} className="min-h-0 overflow-y-auto p-4 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-action-primary-strong" tabIndex={scrollable ? 0 : undefined}
            role={scrollable ? 'region' : undefined} aria-label={scrollable ? `${title ?? ariaLabel}内容` : undefined}>{children}</div>
          {footer && <footer className="flex shrink-0 justify-end gap-3 border-t border-separator-opaque p-4">{footer}</footer>}
        </div>
      </div>
    </ModalDepth.Provider>, document.body,
  )
}
