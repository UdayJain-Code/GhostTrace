/** A marker drawn as light: 43 bars, one for each invisible character that spells the code. */
export function Signature({ bars, className = "", animate = false, delay = 0 }: { bars: number[]; className?: string; animate?: boolean; delay?: number }) {
  return (
    <svg viewBox="0 0 170 24" preserveAspectRatio="none" aria-hidden="true" className={`signature ${animate ? "signature-in" : ""} ${className}`}>
      {bars.map((v, i) => {
        const h = 3 + v * 3;
        return <rect key={i} x={i * 4} y={24 - h} width="1.7" height={h} rx="0.85" style={animate ? { animationDelay: `${delay + i * 9}ms` } : undefined} />;
      })}
    </svg>
  );
}
