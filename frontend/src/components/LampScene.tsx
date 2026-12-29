import { useEffect, useRef } from "react";
import { barsOf } from "../lib";
import { Signature } from "./Signature";

const BARS = barsOf("GT-f7a61c0be24d9358a1b47e6c5d200894");
const Marked = ({ children, lit }: { children: string; lit: boolean }) => (
  <span className="relative inline-block">{children}{lit && <Signature bars={BARS} className="absolute top-[calc(100%-0.2em)] left-0 h-[0.62em] w-[max(100%,4.4em)] fill-[#d5ccff]!" />}</span>
);

/** The same page twice: once as you'd see it in the dark, once under ultraviolet. */
function Brief({ lit }: { lit: boolean }) {
  return (
    <div className={`absolute top-[max(66%,35.5rem)] left-6 w-[560px] sm:top-[max(48%,31rem)] origin-top-left -rotate-3 rounded-[4px] px-9 pt-7 pb-24 font-serif text-[1.05rem] leading-[1.75] lg:top-[11%] lg:left-[49%] lg:w-[740px] lg:px-16 lg:pt-16 lg:text-[1.3rem]
      ${lit ? "bg-[#22177a]/70 text-[#d8d1ff]" : "bg-white/[0.02] text-white/[0.085] shadow-[0_0_0_1px_rgb(255_255_255/0.035)]"}`}>
      <p className="font-sans text-[2.1em] leading-tight font-semibold tracking-[-0.03em]">Project Aurora</p>
      <p className="mt-1 mb-4 font-sans lg:mb-7 text-[0.72em]">Launch brief, version 3. Confidential.</p>
      <p className="hidden lg:block">Aurora brings our cold-chain sensor kit to hospital pharmacies. This brief covers the first city, the people involved and what has to be true before we ship.</p>
      <p data-line={lit ? undefined : ""} className={`my-4 w-fit lg:my-7 text-[1.22em] leading-[2] ${lit ? "text-white" : ""}`}><Marked lit={lit}>The</Marked> Jaipur pilot <Marked lit={lit}>starts</Marked> on 14 May.</p>
      <p>Six pharmacies have agreed to take part. Each one receives four sensors, one gateway and a printed quick-start card. The pilot runs for eight weeks and ends with a joint review.</p>
      <p className="mt-7 font-sans text-[0.95em] font-semibold">Budget</p>
      <p>The approved pilot budget is Rs 18.4 lakh. Hardware takes the largest share, followed by field support. Spending above the approved amount needs a written note from the programme lead.</p>
    </div>
  );
}

/** A dark room, a confidential page, and a UV lamp that follows the pointer. Left alone, it drifts over the marked line. */
export function LampScene() {
  const scene = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scene.current!;
    const line = el.querySelector("[data-line]")!;
    const pointer = { x: 0, y: 0, until: 0 };
    const lamp = { x: innerWidth * 0.2, y: innerHeight * 1.1 };
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const move = (e: PointerEvent) => { if (e.pointerType === "mouse") { pointer.x = e.clientX; pointer.y = e.clientY; pointer.until = performance.now() + 2600; } };
    const place = () => { el.style.setProperty("--x", `${lamp.x}px`); el.style.setProperty("--y", `${lamp.y}px`); };
    let frame = 0;
    const tick = (now: number) => {
      const r = line.getBoundingClientRect();
      const wide = innerWidth >= 1024;
      const rest = { x: r.left + r.width * (0.42 + 0.34 * Math.sin(now / 2100)), y: r.top + r.height * 0.6 + Math.sin(now / 1300) * (wide ? 34 : 16) };
      const goal = now < pointer.until ? pointer : rest;
      const pull = now < pointer.until ? 0.16 : 0.035;
      lamp.x += (goal.x - lamp.x) * pull;
      lamp.y += (goal.y - lamp.y) * pull;
      place();
      frame = requestAnimationFrame(tick);
    };
    if (still) {
      const r = line.getBoundingClientRect();
      lamp.x = r.left + r.width * 0.4; lamp.y = r.top + r.height * 0.6;
      place();
    } else {
      frame = requestAnimationFrame(tick);
      addEventListener("pointermove", move);
    }
    return () => { cancelAnimationFrame(frame); removeEventListener("pointermove", move); };
  }, []);

  return (
    <div ref={scene} aria-hidden="true" className="absolute inset-0 overflow-hidden select-none [--r:150px] lg:[--r:235px]">
      <Brief lit={false} />
      <div className="absolute inset-0" style={{ background: "radial-gradient(circle calc(var(--r) * 2.1) at var(--x) var(--y), rgb(98 64 255 / 0.42), rgb(91 56 255 / 0.13) 42%, transparent 70%)" }} />
      <div className="absolute inset-0" style={{ maskImage: "radial-gradient(circle var(--r) at var(--x) var(--y), #000 45%, rgb(0 0 0 / 0.5) 76%, transparent)" }}><Brief lit /></div>
    </div>
  );
}
