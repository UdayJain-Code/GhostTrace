import { type ReactNode, useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";

export interface Thread { from: string; to: string; tone: "alert" | "allowed"; width?: number; offset?: number; label?: string }
interface Drawn extends Thread { d: string; start: [number, number]; end: [number, number] }

/**
 * Draws curves between elements marked with data-anchor, and keeps them attached as the layout changes.
 * With `trace`, a single thread leaves the mark in violet and arrives in the colour of the decision.
 */
export function Threads({ links, children, className = "", trace = false, delay = 0 }: { links: Thread[]; children: ReactNode; className?: string; trace?: boolean; delay?: number }) {
  const box = useRef<HTMLDivElement>(null);
  const id = useId();
  const [drawn, setDrawn] = useState<Drawn[]>([]);
  const key = JSON.stringify(links);

  const measure = useCallback(() => {
    const root = box.current;
    if (!root) return;
    const origin = root.getBoundingClientRect();
    const find = (name: string) => root.querySelector(`[data-anchor="${CSS.escape(name)}"]`);
    setDrawn((JSON.parse(key) as Thread[]).flatMap((link) => {
      const a = find(link.from), b = find(link.to);
      if (!a || !b) return [];
      const lines = a.getClientRects();
      const from = lines[lines.length - 1], to = b.getBoundingClientRect(), shift = link.offset ?? 0;
      const sideways = to.left > from.right;
      const x1 = (sideways ? from.right + 4 : Math.min(from.left + from.width / 2, from.right - 8)) - origin.left;
      const y1 = (sideways ? from.top + from.height / 2 + shift : from.bottom + 4) - origin.top;
      const x2 = (sideways ? to.left : to.left + to.width / 2) - origin.left;
      const y2 = (sideways ? to.top + to.height / 2 + shift * 0.4 : to.top) - origin.top;
      const reach = sideways ? Math.max(36, (x2 - x1) * 0.5) : Math.max(24, (y2 - y1) * 0.5);
      const c = sideways ? [x1 + reach, y1, x2 - reach, y2] : [x1, y1 + reach, x2, y2 - reach];
      return [{ ...link, d: `M${x1} ${y1}C${c.join(" ")} ${x2} ${y2}`, start: [x1, y1] as [number, number], end: [x2, y2] as [number, number] }];
    }));
  }, [key]);

  useLayoutEffect(measure, [measure]);
  useEffect(() => {
    const observer = new ResizeObserver(measure);
    if (box.current) { observer.observe(box.current); for (const child of box.current.children) observer.observe(child); }
    document.fonts?.ready.then(measure);
    return () => observer.disconnect();
  }, [measure]);

  const at = (ms: number) => ({ animationDelay: `${delay + ms}ms` });
  return (
    <div ref={box} className={`relative ${className}`}>
      {children}
      <svg className="pointer-events-none absolute inset-0 size-full overflow-visible" aria-hidden="true">
        {drawn.map((t, i) => {
          const color = `var(--${t.tone})`, width = t.width ?? 2, step = trace ? 0 : i * 70;
          return (
            <g key={`${key}${t.from}${t.to}${t.tone}`}>
              {trace && (
                <linearGradient id={`${id}${i}`} gradientUnits="userSpaceOnUse" x1={t.start[0]} y1={t.start[1]} x2={t.end[0]} y2={t.end[1]}>
                  <stop offset="0.1" stopColor="var(--mark)" /><stop offset="0.85" stopColor={t.tone === "alert" ? "var(--alert)" : "var(--mark)"} />
                </linearGradient>
              )}
              <path d={t.d} pathLength={1} className="thread" stroke={trace ? `url(#${id}${i})` : color} strokeWidth={width} style={{ ...at(step), ...(trace ? {} : { filter: "none" }) }} />
              {trace && <path d={t.d} pathLength={1} className="thread-spark" stroke="var(--mark-tint)" strokeWidth={width} style={at(120)} />}
              <circle className="thread-end" cx={t.end[0]} cy={t.end[1]} r={width + 2} fill={trace && t.tone !== "alert" ? "var(--mark)" : color} style={at(step + 640)} />
              {t.label && (
                <g className="thread-end" style={at(step)}>
                  <circle cx={t.start[0] + 9} cy={t.start[1]} r="10.5" fill="var(--surface)" stroke={color} strokeWidth="1.5" />
                  <text x={t.start[0] + 9} y={t.start[1] + 4} textAnchor="middle" fontSize="11.5" fontWeight="650" fill={t.tone === "alert" ? color : "var(--mute)"}>{t.label}</text>
                </g>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
