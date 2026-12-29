import { type PointerEvent, useMemo, useRef, useState } from "react";
import type { Excerpt, PageMap, PageWord } from "../api";
import { barsOf, sentenceAt } from "../lib";

export type Range = [number, number];

interface Props {
  image: string; map: PageMap; words: PageWord[]; excerpts: Excerpt[]; range: Range | null;
  onSelect: (range: Range | null) => void; title: string; fresh?: string | null;
}

const spanRects = (words: PageWord[], [a, b]: Range) => {
  const rows: [number, number, number, number][] = [];
  for (const w of words.slice(a, b + 1)) {
    const last = rows.at(-1);
    if (last && Math.abs(last[1] - w[2]) < 4 && w[1] >= last[0]) { last[2] = w[3]; last[3] = Math.max(last[3], w[4]); }
    else rows.push([w[1], w[2], w[3], w[4]]);
  }
  return rows;
};

/** The registered page. Tap a sentence to select it, or drag across words for an exact passage. */
export function PagePicker({ image, map, words, excerpts, range, onSelect, title, fresh }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ start: number; moved: boolean } | null>(null);
  const [hover, setHover] = useState<Range | null>(null);
  const sentences = useMemo(() => {
    const out: Range[] = [];
    for (let i = 0; i < words.length;) { const s = sentenceAt(words, i); out.push(s); i = Math.max(s[1], i) + 1; }
    return out;
  }, [words]);

  const wordAt = (e: PointerEvent) => {
    const m = svg.current!.getScreenCTM()!.inverse();
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m);
    let best = -1, distance = 18;
    words.forEach((w, i) => {
      const dx = Math.max(w[1] - p.x, 0, p.x - w[3]), dy = Math.max(w[2] - p.y, 0, p.y - w[4]);
      const d = Math.hypot(dx, dy * 2);
      if (d < distance) { distance = d; best = i; }
    });
    return best;
  };
  const down = (e: PointerEvent) => {
    const i = wordAt(e);
    drag.current = i < 0 ? null : { start: i, moved: false };
    if (i < 0) onSelect(null);
    else if (e.pointerType === "mouse") svg.current!.setPointerCapture(e.pointerId);
  };
  const move = (e: PointerEvent) => {
    const i = wordAt(e);
    if (drag.current && e.pointerType === "mouse") {
      if (i >= 0 && (i !== drag.current.start || drag.current.moved)) {
        drag.current.moved = true;
        onSelect([Math.min(i, drag.current.start), Math.max(i, drag.current.start)]);
      }
      return;
    }
    if (e.pointerType === "mouse") setHover(i < 0 ? null : sentenceAt(words, i));
  };
  const up = () => {
    if (drag.current && !drag.current.moved) onSelect(sentenceAt(words, drag.current.start));
    drag.current = null;
    setHover(null);
  };

  return (
    <div className="relative overflow-hidden rounded-[3px] bg-(--paper)">
      <img src={image} alt={`Page of ${title}`} width={map.w} height={map.h} className="page-scan page-in block h-auto w-full select-none" draggable={false} />
      <svg ref={svg} viewBox={`0 0 ${map.w} ${map.h}`} className="absolute inset-0 size-full mix-blend-multiply [[data-theme=uv]_&]:mix-blend-screen"
        style={{ cursor: hover ? "pointer" : "text", touchAction: "pan-y" }}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={() => { drag.current = null; }} onPointerLeave={() => setHover(null)}>
        {excerpts.filter((e) => e.active).flatMap((e) => e.rects.map((r, i) => (
          <g key={e.id + i}>
            <rect x={r[0] - 4} y={r[1] - 2} width={r[2] - r[0] + 8} height={r[3] - r[1] + 5} rx="2" fill="var(--mark-tint)" className={e.id === fresh ? "ignite" : ""} />
            {i === 0 && e.token && (
              <svg x={r[0]} y={r[3] - 1.5} width={Math.min(r[2] - r[0], 120)} height="7" viewBox="0 0 170 24" preserveAspectRatio="none" className="invisible-ink">
                <g className="signature">{barsOf(e.token).map((v, n) => <rect key={n} x={n * 4} y={21 - v * 3} width="1.7" height={3 + v * 3} />)}</g>
              </svg>
            )}
          </g>
        )))}
        {hover && spanRects(words, hover).map((r, i) => <rect key={i} x={r[0] - 3} y={r[1] - 1} width={r[2] - r[0] + 6} height={r[3] - r[1] + 2} fill="var(--sunken)" />)}
        {range && spanRects(words, range).map((r, i) => <rect key={i} x={r[0] - 3} y={r[1] - 1} width={r[2] - r[0] + 6} height={r[3] - r[1] + 2} fill="var(--mark-tint)" stroke="var(--mark)" strokeWidth="1.2" rx="2" />)}
      </svg>
      {/* The same choice for keyboard and screen-reader users. */}
      <div className="sr-only">
        {sentences.map((s) => (
          <button key={s[0]} type="button" onClick={() => onSelect(s)} aria-pressed={range?.[0] === s[0] && range[1] === s[1]}>
            Select: {words.slice(s[0], s[1] + 1).map((w) => w[0]).join(" ")}
          </button>
        ))}
      </div>
    </div>
  );
}
