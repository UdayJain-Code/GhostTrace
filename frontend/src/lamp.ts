/** The UV lamp: the app's dark theme, and the moment that switches it on. */
import { useEffect, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";

const KEY = "ghosttrace-lamp";
const listeners = new Set<() => void>();
let on = false;
try { on = localStorage.getItem(KEY) === "on"; } catch { /* storage can be blocked */ }

function apply() {
  document.documentElement.dataset.theme = on ? "uv" : "day";
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", on ? "#08070d" : "#f3f3f5");
}
apply();

const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Runs `change`, letting the new view spread outward from an element as a circle of light. `settle` waits for it to render. */
export function spreadFrom(element: Element | null, change: () => void, settle = 0) {
  if (!document.startViewTransition || still()) return change();
  const root = document.documentElement;
  const box = element?.getBoundingClientRect();
  const x = box ? box.left + box.width / 2 : innerWidth / 2, y = box ? box.top + box.height / 2 : innerHeight / 2;
  root.style.setProperty("--lamp-x", `${x}px`);
  root.style.setProperty("--lamp-y", `${y}px`);
  root.style.setProperty("--lamp-r", `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`);
  root.classList.add("lamp-switch");
  document.startViewTransition(async () => {
    flushSync(change);
    if (settle) await new Promise((done) => setTimeout(done, settle));
  }).finished.finally(() => root.classList.remove("lamp-switch"));
}

export function toggleLamp(from: Element | null = document.querySelector("[data-lamp]")) {
  spreadFrom(from, () => {
    on = !on;
    try { localStorage.setItem(KEY, on ? "on" : "off"); } catch { /* keeps working for this visit */ }
    apply();
    listeners.forEach((l) => l());
  });
}

export const useLamp = () => useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => on);

/** Press U anywhere outside a text box. */
export function useLampKey() {
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== "u" || e.metaKey || e.ctrlKey || e.altKey || (e.target as Element).closest("input, textarea, select, [contenteditable]")) return;
      toggleLamp();
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, []);
}
