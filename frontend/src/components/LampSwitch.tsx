import { toggleLamp, useLamp } from "../lamp";

function Lamp({ on }: { on: boolean }) {
  return (
    <svg viewBox="0 0 20 20" className="size-[18px] shrink-0" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="2.75" y="4" width="14.5" height="4.5" rx="2.25" fill={on ? "var(--mark)" : "none"} stroke={on ? "var(--mark)" : "currentColor"} />
      <path d="M5.6 11.6 4.6 15.5M10 11.6v4.4M14.4 11.6l1 3.9" stroke={on ? "var(--mark)" : "currentColor"} opacity={on ? 1 : 0.35} />
    </svg>
  );
}

/** Daylight or ultraviolet. Under the lamp, hidden marks glow. */
export function LampSwitch({ compact = false }: { compact?: boolean }) {
  const on = useLamp();
  return (
    <button type="button" role="switch" aria-checked={on} aria-label="UV lamp" title="Show hidden marks (U)" data-lamp onClick={(e) => toggleLamp(e.currentTarget)}
      className={compact ? "grid size-10 place-items-center rounded-full text-ink hover:bg-sunken" : "flex h-10 w-full items-center gap-2.5 rounded-[10px] px-2.5 text-sm font-medium text-ink hover:bg-sunken"}>
      <Lamp on={on} />
      {!compact && (<>
        UV lamp
        <span className={`ml-auto flex h-[18px] w-[30px] items-center rounded-full p-[2px] transition-colors duration-300 ${on ? "bg-mark" : "bg-line-strong"}`}>
          <span className={`size-[14px] rounded-full bg-surface transition-transform duration-300 ease-settle ${on ? "translate-x-3" : ""}`} />
        </span>
      </>)}
    </button>
  );
}
