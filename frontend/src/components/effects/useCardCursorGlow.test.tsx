import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useCardCursorGlow } from './useCardCursorGlow'

// These are synthetic jsdom pointer events, not browser/device touch acceptance.
function Fixture({ includePortals = false }: { includePortals?: boolean }) {
  const ref = useCardCursorGlow<HTMLDivElement>(includePortals)
  return <div ref={ref} data-testid="root"><article data-cursor-card data-testid="first">First</article><article data-cursor-card data-testid="second">Second</article></div>
}

let frames: Map<number, FrameRequestCallback>
let nextFrame: number
beforeEach(() => {
  vi.useFakeTimers()
  frames = new Map()
  nextFrame = 0
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    frames.set(++nextFrame, callback)
    return nextFrame
  })
  vi.stubGlobal('cancelAnimationFrame', (id: number) => { frames.delete(id) })
})
afterEach(() => {
  cleanup()
  vi.clearAllTimers()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function pointer(target: Element, type: string, pointerType = 'mouse', x = 60, y = 80) {
  const event = new MouseEvent(type, { bubbles: true, clientX: x, clientY: y })
  Object.defineProperty(event, 'pointerType', { value: pointerType })
  fireEvent(target, event)
}
function flushFrame() {
  act(() => {
    const pending = [...frames.values()]
    frames.clear()
    pending.forEach(callback => callback(0))
  })
}
function expectCleared(card: HTMLElement) {
  expect(card).not.toHaveAttribute('data-cursor-glow')
  expect(card.style.getPropertyValue('--cursor-glow-x')).toBe('')
  expect(card.style.getPropertyValue('--cursor-glow-y')).toBe('')
}

describe('card cursor glow — synthetic jsdom lifecycle, not device verification', () => {
  it('coalesces mouse movement into a frame, follows card coordinates and clears 180ms after leaving', () => {
    render(<Fixture />)
    const card = screen.getByTestId('first')
    vi.spyOn(card, 'getBoundingClientRect').mockReturnValue({ left: 10, top: 20 } as DOMRect)
    Object.defineProperty(card, 'clientLeft', { value: 2 })
    Object.defineProperty(card, 'clientTop', { value: 3 })
    pointer(card, 'pointermove', 'mouse', 30, 40)
    pointer(card, 'pointermove', 'mouse', 60, 80)
    expect(frames.size).toBe(1)
    expect(card).not.toHaveAttribute('data-cursor-glow')
    flushFrame()
    expect(card).toHaveAttribute('data-cursor-glow', 'active')
    expect(card.style.getPropertyValue('--cursor-glow-x')).toBe('48px')
    expect(card.style.getPropertyValue('--cursor-glow-y')).toBe('57px')
    pointer(card, 'pointermove', 'mouse', 90, 120)
    flushFrame()
    expect(card.style.getPropertyValue('--cursor-glow-x')).toBe('78px')
    expect(card.style.getPropertyValue('--cursor-glow-y')).toBe('97px')
    pointer(screen.getByTestId('root'), 'pointerleave')
    expect(card).toHaveAttribute('data-cursor-glow', 'idle')
    act(() => vi.advanceTimersByTime(179))
    expect(card.style.getPropertyValue('--cursor-glow-x')).toBe('78px')
    act(() => vi.advanceTimersByTime(1))
    expectCleared(card)
  })

  for (const includePortals of [false, true]) {
    describe(includePortals ? 'document and portal subscription' : 'root subscription', () => {
      it.each(['pointerdown', 'pointermove'])('cancels an existing mouse glow on touch %s and allows later mouse movement', type => {
        render(<Fixture includePortals={includePortals} />)
        const card = screen.getByTestId('first')
        pointer(card, 'pointermove')
        flushFrame()
        expect(card).toHaveAttribute('data-cursor-glow', 'active')
        pointer(card, type, 'touch')
        expect(card).toHaveAttribute('data-cursor-glow', 'idle')
        expect(frames.size).toBe(0)
        act(() => vi.advanceTimersByTime(180))
        expectCleared(card)
        pointer(card, 'pointermove')
        flushFrame()
        expect(card).toHaveAttribute('data-cursor-glow', 'active')
      })

      it.each(['pointerdown', 'pointermove'])('cancels a pending mouse frame on touch %s without activating a fresh touch glow', type => {
        render(<Fixture includePortals={includePortals} />)
        const card = screen.getByTestId('first')
        pointer(card, type, 'touch')
        expectCleared(card)
        expect(frames.size).toBe(0)
        pointer(card, 'pointermove')
        expect(frames.size).toBe(1)
        pointer(card, type, 'touch')
        flushFrame()
        expect(card).not.toHaveAttribute('data-cursor-glow', 'active')
        act(() => vi.advanceTimersByTime(180))
        expectCleared(card)
      })

      it('does not cancel desktop mouse glow on mouse pointerdown', () => {
        render(<Fixture includePortals={includePortals} />)
        const card = screen.getByTestId('first')
        pointer(card, 'pointermove')
        flushFrame()
        pointer(card, 'pointerdown')
        expect(card).toHaveAttribute('data-cursor-glow', 'active')
        expect(vi.getTimerCount()).toBe(0)
      })

      it('cleans active/fading cards, queued frames, timers and subscriptions on unmount', () => {
        const { unmount } = render(<Fixture includePortals={includePortals} />)
        const root = screen.getByTestId('root')
        const first = screen.getByTestId('first')
        const second = screen.getByTestId('second')
        pointer(first, 'pointermove')
        flushFrame()
        pointer(second, 'pointermove')
        expect(first).toHaveAttribute('data-cursor-glow', 'idle')
        expect(frames.size).toBe(1)
        expect(vi.getTimerCount()).toBe(1)
        unmount()
        expectCleared(first)
        expectCleared(second)
        expect(frames.size).toBe(0)
        expect(vi.getTimerCount()).toBe(0)
        document.body.appendChild(root)
        try {
          pointer(first, 'pointermove')
          pointer(first, 'pointerdown', 'touch')
          flushFrame()
          expectCleared(first)
          expect(frames.size).toBe(0)
          expect(vi.getTimerCount()).toBe(0)
        } finally { root.remove() }
      })
    })
  }
})
