import { equitySeries } from "@/lib/mock-data";

export function EquitySpark({ className }: { className?: string }) {
  const values = equitySeries.map((d) => d.value);
  const min = Math.min(...values) - 200;
  const max = Math.max(...values) + 200;
  const w = 560;
  const h = 160;
  const points = values.map((v, i) => {
    const x = (i / (values.length - 1)) * w;
    const y = h - ((v - min) / (max - min)) * h;
    return `${x},${y}`;
  });
  const path = points
    .map((p, i) => (i === 0 ? `M ${p}` : `L ${p}`))
    .join(" ");
  const area = `${path} L ${w},${h} L 0,${h} Z`;

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className={className}
      role="img"
      aria-label="Sample equity trend"
    >
      <defs>
        <linearGradient id="eqFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#c8f542" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#c8f542" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill="url(#eqFill)" />
      <path
        d={path}
        fill="none"
        stroke="#c8f542"
        strokeWidth="2.5"
        className="pb-chart-line"
      />
    </svg>
  );
}
