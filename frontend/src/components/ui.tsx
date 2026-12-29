import { AlertTriangle, Check, CircleHelp, Copy, X } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import type { Decision, Status } from "../api";
import { barsIn, hasHidden, statusName, TOKEN, withoutHidden } from "../lib";
import { Signature } from "./Signature";

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg viewBox="0 0 20 20" className="size-5" aria-hidden="true">
        <path d="M2.5 4h15M2.5 16h9" stroke="var(--ink)" strokeWidth="2.6" strokeLinecap="round" opacity="0.28" />
        <path d="M2.5 10h15" stroke="var(--mark)" strokeWidth="3.4" strokeLinecap="round" />
      </svg>
      <span className="text-[1.0625rem] font-semibold tracking-[-0.03em] text-ink">GhostTrace</span>
    </span>
  );
}

export function PageHead({ title, children, actions }: { title: ReactNode; children?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
      <div className="max-w-[46rem]">
        <h1>{title}</h1>
        {children && <p className="mt-2.5 max-w-[40rem] text-[1rem] text-mute">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

/** Evidence text with the hidden words drawn as redaction bars. */
export function Redacted({ text, className = "" }: { text: string; className?: string }) {
  const parts = text.split("[REDACTED]");
  return (
    <span className={`${text.startsWith("Whole file,") ? "font-sans" : "font-serif"} ${className}`}>
      {parts.map((part, i) => (
        <span key={i}>{i > 0 && <span className="bar" role="img" aria-label="hidden words" />}{part}</span>
      ))}
    </span>
  );
}

const WORD_WITH_MARK = /(\S*?[\ufe00-\ufe07](?:[\ufe08-\ufe0f][\ufe00-\ufe07]){21}\S*)/;

/**
 * Text with its marks picked out: visible codes as chips, hidden ones as the signature under the word that carries them.
 * `ink="invisible"` keeps hidden marks unseen until the lamp is on.
 */
export function WithCodes({ text, anchor, ink = "shown", delay = 0 }: { text: string; anchor?: string; ink?: "shown" | "invisible"; delay?: number }) {
  const codes = text.match(TOKEN) ?? [];
  const bare = codes.length === 0;
  const words = (part: string) => part.split(WORD_WITH_MARK).map((w, i) => {
    const bars = i % 2 ? barsIn(w) : null;
    if (!bars) return withoutHidden(w);
    return (
      <span key={i} className="relative inline-block" title={ink === "shown" ? "This word carries the hidden mark" : undefined}>
        {withoutHidden(w)}
        <Signature bars={bars} animate={ink === "shown"} delay={delay} className={`absolute top-[calc(100%-0.28em)] left-0 h-[0.42em] w-[max(100%,4.2em)] ${ink === "invisible" ? "invisible-ink" : ""}`} />
      </span>
    );
  });
  const show = ink === "invisible" || bare;
  return (
    <span data-anchor={bare ? anchor : undefined} className={show && hasHidden(text) ? bare ? "leading-[2.35]" : "leading-[2.5]" : undefined}>
      {text.split(TOKEN).map((part, i) => (
        <span key={i}>
          {show ? words(part) : withoutHidden(part)}
          {codes[i] && (
            <span data-anchor={i === 0 ? anchor : undefined}
              className="code rounded-[5px] bg-mark-tint px-1.5 py-1 break-all text-mark [box-decoration-break:clone] sm:whitespace-nowrap">{codes[i]}</span>
          )}
        </span>
      ))}
    </span>
  );
}

const decisionStyle: Record<Decision, [string, string]> = {
  ALERT: ["Alert", "bg-alert-tint text-alert"],
  LOG_ONLY: ["Logged", "bg-sunken text-body"],
  REVIEW: ["Review", "bg-sunken text-ink"],
};
export function DecisionTag({ decision }: { decision: Decision }) {
  const [name, style] = decisionStyle[decision];
  return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${style}`}>{name}</span>;
}

export function StatusTag({ status }: { status: Status }) {
  const dot = { OPEN: "bg-alert", REVIEWING: "bg-ink", RESOLVED: "bg-line-strong" }[status];
  return (
    <span className="inline-flex items-center gap-2 text-sm font-medium whitespace-nowrap text-ink">
      <span className={`size-2 rounded-full ${dot}`} />{statusName[status]}
    </span>
  );
}

export function Notice({ children, tone = "alert" }: { children: ReactNode; tone?: "alert" | "plain" }) {
  const Icon = tone === "alert" ? AlertTriangle : CircleHelp;
  return (
    <div role={tone === "alert" ? "alert" : undefined}
      className={`flex gap-2.5 rounded-lg px-3.5 py-3 text-sm ${tone === "alert" ? "bg-alert-tint text-ink" : "bg-sunken text-body"}`}>
      <Icon className={`mt-0.5 size-4 shrink-0 ${tone === "alert" ? "text-alert" : ""}`} aria-hidden="true" /><div>{children}</div>
    </div>
  );
}

export function LoadState({ query, children }: { query: { isPending: boolean; error: Error | null; refetch: () => unknown }; children?: ReactNode }) {
  if (query.error) {
    return (
      <div className="max-w-xl"><Notice>
        <p>{query.error.message}</p>
        <button className="mt-1 font-semibold underline underline-offset-3" onClick={() => query.refetch()}>Try again</button>
      </Notice></div>
    );
  }
  if (query.isPending) {
    return (
      <div role="status" aria-label="Loading" className="grid max-w-3xl animate-pulse gap-3 pt-2">
        {[70, 92, 84, 40].map((w) => <div key={w} className="h-4 rounded-sm bg-ghost" style={{ width: `${w}%` }} />)}
      </div>
    );
  }
  return children;
}

export function CopyButton({ text, label, className = "btn" }: { text: string; label: string; className?: string }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setState("done"); } catch { setState("failed"); }
    setTimeout(() => setState("idle"), 1800);
  };
  return (
    <button type="button" className={className} onClick={copy}>
      {state === "done" ? <Check className="size-4" /> : <Copy className="size-4" />}
      <span aria-live="polite">{state === "done" ? "Copied" : state === "failed" ? "Copy blocked" : label}</span>
    </button>
  );
}

export function Segmented<T extends string>({ value, options, onChange, label }: {
  value: T | null; options: { value: T; label: ReactNode }[]; onChange: (v: T) => void; label: string;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex max-w-full gap-0.5 overflow-x-auto rounded-full bg-sunken p-0.5">
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}
          className={`inline-flex min-h-9 items-center gap-2 rounded-full px-3.5 text-sm font-medium transition-colors whitespace-nowrap ${value === o.value ? "bg-surface text-ink shadow-[0_1px_3px_rgb(0_0_0/0.14)]" : "text-mute hover:text-ink"}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Modal({ onClose, children, label, drawer = false }: { onClose: () => void; children: ReactNode; label: string; drawer?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} aria-label={label} onClose={onClose}
      onClick={(e) => e.target === ref.current && ref.current?.close()}
      className={drawer ? "drawer bg-surface" : "modal m-auto w-[min(560px,calc(100vw-2rem))] rounded-[20px] bg-raised"}>
      <div className="relative">
        <button type="button" aria-label="Close" onClick={() => ref.current?.close()}
          className="absolute top-4 right-4 z-10 grid size-10 place-items-center rounded-full text-mute hover:bg-sunken hover:text-ink">
          <X className="size-5" />
        </button>
        {children}
      </div>
    </dialog>
  );
}
