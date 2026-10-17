import { useEffect, useState } from 'react'

/**
 * Tracks an element's content width so SVG text can be drawn at real pixel size.
 * Returns a callback ref, so the observed element may change between renders.
 */
export function useElementWidth<T extends HTMLElement>(fallback = 640) {
  const [element, setElement] = useState<T | null>(null)
  const [width, setWidth] = useState(fallback)
  useEffect(() => {
    if (!element) return
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.round(entry.contentRect.width)
      if (next > 0) setWidth(next)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [element])
  return [setElement, width] as const
}
