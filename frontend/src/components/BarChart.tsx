export type Bar = { label: string; value: number };

const W = 320;
const H = 180;
const TOP = 22; // room for the value label above the tallest bar
const BOTTOM = 24; // room for the period label under the axis

/** Where each bar goes. Pure, so it can be tested without drawing anything. Positive values rise above the zero line,
 *  negative ones (money back) hang below it. */
export function barGeometry(bars: Bar[]) {
  const max = Math.max(0, ...bars.map((b) => b.value));
  const min = Math.min(0, ...bars.map((b) => b.value));
  const span = max - min || 1;
  const plot = H - TOP - BOTTOM;
  const zeroY = TOP + (max / span) * plot;
  const slot = W / Math.max(bars.length, 1);
  const width = Math.min(slot * 0.6, 56);
  return {
    zeroY,
    bars: bars.map((b, i) => {
      const height = Math.max((Math.abs(b.value) / span) * plot, b.value === 0 ? 0 : 1);
      return {
        ...b,
        x: slot * i + (slot - width) / 2,
        width,
        y: b.value >= 0 ? zeroY - height : zeroY,
        height,
        centre: slot * i + slot / 2,
      };
    }),
  };
}

/** A small bar chart in plain SVG (no chart library; colours and sizes are attributes and classes, which the strict
 *  Content-Security-Policy allows). The data is also given as a table next to it, so the picture is never the only way
 *  to read the numbers. */
export function BarChart({ bars, format, title }: { bars: Bar[]; format: (n: number) => string; title: string }) {
  const g = barGeometry(bars);
  const last = g.bars.length - 1;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} className="mx-auto h-auto w-full max-w-lg">
      <line x1={0} x2={W} y1={g.zeroY} y2={g.zeroY} className="stroke-line-strong" strokeWidth={1} />
      {g.bars.map((b, i) => (
        <g key={b.label}>
          {/* the newest period is the one you came to look at; earlier ones recede */}
          <rect
            x={b.x}
            y={b.y}
            width={Math.min(b.width, 34)}
            height={b.height}
            rx={2}
            transform={`translate(${(b.width - Math.min(b.width, 34)) / 2} 0)`}
            className={b.value < 0 ? "fill-ok" : i === last ? "fill-accent" : "fill-line-strong"}
          />
          <text x={b.centre} y={b.value >= 0 ? b.y - 6 : b.y + b.height + 13} textAnchor="middle" className={`num text-[10px] ${i === last ? "fill-ink" : "fill-ink-3"}`}>
            {format(b.value)}
          </text>
          <text x={b.centre} y={H - 6} textAnchor="middle" className="num fill-ink-3 text-[10px]">
            {b.label}
          </text>
        </g>
      ))}
    </svg>
  );
}
