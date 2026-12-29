import type { PageMap, Rect } from "../api";

interface Props {
  map: PageMap;
  marked?: Rect[] | null;
  whole?: boolean;
  tone?: "mark" | "alert";
  anchor?: string;
  label: string;
  className?: string;
  /** Shared name, so the page carries over when you open the document. */
  morph?: string;
  /** Milliseconds before the source lights up. */
  ignite?: number;
}

/** A page with its text removed: only the layout is left, plus the lines that matter. */
export function GhostPage({ map, marked, whole = false, tone = "mark", anchor, label, className = "", morph, ignite }: Props) {
  const color = `var(--${tone})`, tint = `var(--${tone}-tint)`;
  const inside = (r: Rect) => marked?.some((m) => r[1] < m[3] - 2 && r[3] > m[1] + 2 && r[0] < m[2] && r[2] > m[0]);
  const lit = ignite === undefined ? {} : { className: "ignite", style: { animationDelay: `${ignite}ms` } };
  return (
    <svg viewBox={`0 0 ${map.w} ${map.h}`} role="img" aria-label={label} className={`sheet block ${className}`} style={morph ? { viewTransitionName: morph } : undefined}>
      {whole && (
        <g {...lit}>
          <rect data-anchor={anchor} width={map.w} height={map.h} fill={tint} />
          <rect x="3" y="3" width={map.w - 6} height={map.h - 6} fill="none" stroke={color} strokeWidth="6" />
        </g>
      )}
      {map.lines.map((r, i) => {
        const h = (r[3] - r[1]) * 0.42;
        return <rect key={i} x={r[0]} y={r[1] + (r[3] - r[1] - h) / 2} width={r[2] - r[0]} height={h} rx={h / 2}
          fill={whole ? color : inside(r) ? "transparent" : "var(--ghost)"} opacity={whole ? 0.32 : 1} />;
      })}
      {marked?.map((r, i) => (
        <g key={i} {...lit}>
          <rect data-anchor={i === 0 ? anchor : undefined} x={r[0] - 9} y={r[1] - 5} width={r[2] - r[0] + 18} height={r[3] - r[1] + 10} rx="4" fill={tint} />
          <rect x={r[0]} y={r[1] + (r[3] - r[1]) * 0.27} width={r[2] - r[0]} height={(r[3] - r[1]) * 0.46} rx="3" fill={color}
            style={tone === "mark" ? { filter: "var(--glow)" } : undefined} />
        </g>
      ))}
    </svg>
  );
}

/** A page nobody registered: just an outline. */
export function NoPage({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 595 842" className={`block ${className}`} aria-hidden="true">
      <rect x="2" y="2" width="591" height="838" rx="4" fill="none" stroke="var(--line-strong)" strokeWidth="2.5" strokeDasharray="3 12" strokeLinecap="round" />
    </svg>
  );
}
