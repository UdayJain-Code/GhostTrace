import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, FileText, Inbox, LayoutDashboard, ListChecks, LogOut, ScrollText, X } from "lucide-react";
import { Component, type ReactNode, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { api, type IncidentRow, type Pulse, type Session, type User } from "../api";
import { useLampKey } from "../lamp";
import { LampSwitch } from "./LampSwitch";
import { Logo, Redacted } from "./ui";

const items = [
  ["/", "Overview", LayoutDashboard], ["/documents", "Documents", FileText], ["/test", "Destinations", Inbox],
  ["/incidents", "Incidents", CircleAlert], ["/audit", "Audit history", ScrollText], ["/validation", "Validation", ListChecks],
] as const;

/** Polls a tiny endpoint, so incidents from real folders and mailboxes show up without a refresh. */
function useLiveIncidents() {
  const client = useQueryClient();
  const { pathname } = useLocation();
  const [fresh, setFresh] = useState<IncidentRow | null>(null);
  const seen = useRef<number | null>(null);
  const pulse = useQuery({ queryKey: ["pulse"], queryFn: () => api<Pulse>("/pulse"), refetchInterval: 3000, staleTime: 0 });
  const latest = pulse.data?.latest;
  useEffect(() => {
    if (!pulse.data) return;
    const number = latest?.number ?? 0;
    if (seen.current !== null && number > seen.current) {
      for (const k of ["overview", "incidents", "audit", "events"]) client.invalidateQueries({ queryKey: [k] });
      // The sender of a test message is already looking at the result.
      if (!client.isMutating() && !document.querySelector("[data-trace]")) setFresh(latest!);
    }
    seen.current = number;
  }, [pulse.data, latest, client]);
  useEffect(() => { if (pathname.startsWith("/incidents/")) setFresh(null); }, [pathname]);
  useEffect(() => {
    if (!fresh) return;
    const timer = setTimeout(() => setFresh(null), 12000);
    return () => clearTimeout(timer);
  }, [fresh]);
  return { open: pulse.data?.open ?? 0, fresh, dismiss: () => setFresh(null) };
}

class CrashGuard extends Component<{ children: ReactNode; path: string }, { path: string | null }> {
  state = { path: null };
  static getDerivedStateFromError() { return { path: "" }; }
  componentDidCatch() { this.setState({ path: this.props.path }); }
  componentDidUpdate() { if (this.state.path && this.state.path !== this.props.path) this.setState({ path: null }); }
  render() {
    if (this.state.path === null) return this.props.children;
    return (
      <div className="max-w-xl"><h1>This screen stopped working</h1>
        <p className="mt-2 mb-5">Your data is safe. Reload to carry on.</p>
        <button className="btn btn-main" onClick={() => location.reload()}>Reload</button></div>
    );
  }
}

export function Shell({ user }: { user: User }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const live = useLiveIncidents();
  useEffect(() => {
    const name = items.find(([to]) => (to === "/" ? pathname === "/" : pathname.startsWith(to)))?.[1];
    document.title = `${live.open ? `(${live.open}) ` : ""}${name ? `${name} | ` : ""}GhostTrace`;
  }, [pathname, live.open]);
  const leave = useMutation({
    mutationFn: () => api("/auth/logout", "POST"),
    onSuccess: () => { const demo = client.getQueryData<Session>(["session"])?.demo ?? false; client.clear(); navigate("/"); client.setQueryData<Session>(["session"], { demo, user: null }); },
  });
  const main = useRef<HTMLElement>(null);
  const screen = pathname.startsWith("/incidents") ? "/incidents" : pathname;
  useEffect(() => { main.current?.scrollTo(0, 0); if (innerWidth < 1024) scrollTo(0, 0); }, [screen]);
  useLampKey();
  const active = items.findIndex(([to]) => (to === "/" ? pathname === "/" : pathname.startsWith(to)));
  return (
    <div className="min-h-dvh bg-canvas lg:grid lg:h-dvh lg:grid-cols-[236px_minmax(0,1fr)] lg:overflow-hidden">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-raised focus:p-3">Skip to content</a>
      <aside className="flex items-center justify-between px-4 py-2.5 lg:flex-col lg:items-stretch lg:justify-start lg:px-3 lg:py-5">
        <div className="lg:px-2.5"><Logo /></div>
        <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-6 border-t border-line bg-surface/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl lg:relative lg:mt-8 lg:flex lg:flex-col lg:gap-0.5 lg:border-0 lg:bg-transparent lg:pb-0 lg:backdrop-blur-none">
          {active >= 0 && <span aria-hidden="true" className="absolute inset-x-0 top-0 hidden h-9 rounded-[10px] bg-surface shadow-[0_0_0_1px_var(--line),0_1px_2px_rgb(0_0_0/0.05)] transition-transform duration-[420ms] ease-settle lg:block" style={{ transform: `translateY(${active * 38}px)` }} />}
          {items.map(([to, name, Icon]) => (
            <NavLink key={to} to={to} end={to === "/"} viewTransition
              className={({ isActive }) => `relative flex flex-col items-center gap-1 px-0.5 py-2.5 text-[11px] leading-none font-medium transition-colors lg:h-9 lg:flex-row lg:gap-2.5 lg:rounded-[10px] lg:px-2.5 lg:py-0 lg:text-sm ${isActive ? "text-ink" : "text-mute hover:text-ink"}`}>
              <span className="relative"><Icon className="size-5 shrink-0 lg:size-[17px]" strokeWidth={1.75} aria-hidden="true" />
                {to === "/incidents" && live.open > 0 && <span className="absolute -top-1 -right-1.5 size-2.5 rounded-full border-2 border-surface bg-alert lg:hidden" />}</span>
              <span className="lg:hidden">{to === "/test" ? "Test" : name.split(" ")[0]}</span><span className="hidden lg:inline">{name}</span>
              {to === "/incidents" && live.open > 0 && <span className="hidden min-w-5 rounded-full bg-alert-tint px-1.5 py-1 text-center text-xs leading-none font-semibold text-alert lg:ml-auto lg:inline" aria-label={`${live.open} open`}>{live.open}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center gap-1 lg:mt-auto lg:grid lg:gap-2">
          <div className="hidden lg:block"><LampSwitch /></div>
          <div className="lg:hidden"><LampSwitch compact /></div>
          <div className="flex items-center gap-1 lg:border-t lg:border-line lg:pt-3 lg:pl-2.5">
            <div className="hidden text-sm leading-tight sm:block lg:flex-1">
              <div className="font-medium text-ink">{user.name}</div>
              <div className="mt-0.5 text-xs text-mute">{user.role === "OWNER" ? "Document owner" : "Security analyst"}</div>
            </div>
            <button type="button" onClick={() => leave.mutate()} aria-label="Sign out" title="Sign out" className="grid size-10 place-items-center rounded-full text-mute hover:bg-sunken hover:text-ink">
              <LogOut className="size-[17px]" strokeWidth={1.75} />
            </button>
          </div>
        </div>
      </aside>
      <main id="main" ref={main} className="bg-surface lg:my-2.5 lg:mr-2.5 lg:overflow-y-auto lg:rounded-[18px] lg:shadow-[0_0_0_1px_var(--line),0_1px_3px_rgb(0_0_0/0.04)]">
        <div className="mx-auto w-full max-w-[1160px] px-4 pt-8 pb-28 sm:px-8 lg:px-12 lg:pt-12 lg:pb-16"><CrashGuard path={pathname}><Outlet /></CrashGuard></div>
      </main>
      <div aria-live="assertive" className="pointer-events-none fixed inset-x-3 top-3 z-40 flex justify-end sm:inset-x-6 sm:top-6">
        {live.fresh && (
          <div className="notice pointer-events-auto flex w-full max-w-[400px] items-start gap-3 rounded-2xl bg-raised p-4 shadow-(--lift)">
            <span className="mt-[7px] size-2 shrink-0 rounded-full bg-alert" aria-hidden="true" />
            <Link to={`/incidents/${live.fresh.id}`} onClick={live.dismiss} className="min-w-0 flex-1">
              <span className="font-medium text-ink">{live.fresh.document.title} turned up in {live.fresh.destination.name}</span>
              <span className="mt-1 block leading-snug text-body"><Redacted text={live.fresh.evidence} /></span>
              <span className="link mt-2 inline-block text-sm">Open incident {live.fresh.number}</span>
            </Link>
            <button type="button" aria-label="Dismiss" onClick={live.dismiss} className="-m-1.5 grid size-9 shrink-0 place-items-center rounded-full text-mute hover:bg-sunken hover:text-ink"><X className="size-4" /></button>
          </div>
        )}
      </div>
    </div>
  );
}
