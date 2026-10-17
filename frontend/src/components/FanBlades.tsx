/** Three-blade fan drawn around (0, 0); size it with a parent transform. */
export function FanBlades({ className }: { className?: string }) {
  return (
    <g className={className}>
      {[0, 120, 240].map((angle) => (
        <ellipse key={angle} cx="0" cy="-9" rx="5.5" ry="10" transform={`rotate(${angle})`} />
      ))}
      <circle r="3.5" />
    </g>
  )
}
