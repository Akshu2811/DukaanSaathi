/**
 * The voice mark: a still row of sound bars. It is decoration only (hidden from screen readers),
 * and it does not move, so it never suggests that the app is listening when it is not.
 */
const BARS = [6, 12, 20, 30, 18, 38, 26, 44, 30, 20, 34, 16, 24, 12, 8]

export function Waveform({ className = '', bars = BARS.length }: { className?: string; bars?: number }) {
  const shown = BARS.slice(0, bars)
  const width = shown.length * 8 - 4
  return (
    <svg aria-hidden viewBox={`0 0 ${width} 48`} className={className} fill="currentColor">
      {shown.map((height, index) => (
        <rect key={index} x={index * 8} y={(48 - height) / 2} width="4" height={height} rx="2" />
      ))}
    </svg>
  )
}
