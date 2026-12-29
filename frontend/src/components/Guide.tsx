import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { api, type Overview, type Session, type User } from "../api";
import { Notice } from "./ui";

/** Walks a first-time visitor through one full leak. Progress comes from the workspace itself. */
export function Guide({ data }: { data: Overview }) {
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const doc = data.documents.find((d) => d.title.startsWith("Project Aurora"));
  const alerts = data.flows.find((f) => f.document_id === doc?.id && f.decision === "ALERT")?.count ?? 0;
  const steps = [
    { name: "Register the brief", note: "A synthetic PDF is ready for you.", to: "/documents?register=sample", state: null, done: !!doc },
    { name: "Mark the Jaipur line", note: "Tap it on the page, then Mark line.", to: `/documents/${doc?.id}`, state: null, done: !!doc?.markers },
    { name: "Leak it", note: "Send it to the shared inbox.", to: "/test", state: { doc: doc?.id, load: "marked" }, done: alerts >= 1 },
    { name: "Now delete the code", note: "Leak it again. It's still traced.", to: "/test", state: { doc: doc?.id, load: "stripped" }, done: alerts >= 2 },
  ];
  const next = steps.findIndex((s) => !s.done);
  const reset = useMutation({
    mutationFn: () => api<User>("/auth/demo/reset", "POST"),
    onSuccess: (user) => { setAsking(false); client.setQueryData<Session>(["session"], { user, demo: true }); client.removeQueries({ predicate: (q) => q.queryKey[0] !== "session" }); },
  });
  return (
    <section aria-label="Guided demo" className="mb-12">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h2>{next < 0 ? "You've traced a leak, twice" : "Trace a leak in one minute"}</h2>
        {asking ? (
          <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-mute">This erases everything in the demo workspace.
            <button className="font-medium text-alert underline underline-offset-4" disabled={reset.isPending} onClick={() => reset.mutate()}>{reset.isPending ? "Resetting" : "Erase and start over"}</button>
            <button className="font-medium text-ink" onClick={() => setAsking(false)}>Cancel</button></span>
        ) : <button className="text-sm text-mute hover:text-ink" onClick={() => setAsking(true)}>Start over</button>}
      </div>
      <ol className="grid gap-x-5 gap-y-1 sm:grid-cols-2 xl:grid-cols-4">
        {steps.map((s, i) => {
          const now = i === next;
          const body = (<>
            <span className="absolute inset-x-0 top-0 h-[3px] overflow-hidden rounded-full bg-line"><span className={`block h-full origin-left rounded-full bg-ink transition-transform duration-700 ease-settle ${s.done ? "" : now ? "scale-x-[0.12]" : "scale-x-0"}`} /></span>
            <span className="flex min-h-7 items-center justify-between gap-3">
              <span className={`font-medium ${s.done || now ? "text-ink" : "text-mute"}`}>{s.name}</span>
              {s.done ? <Check className="size-4 shrink-0 text-ink" strokeWidth={2.25} aria-label="Done" />
                : now && <span className="grid size-7 shrink-0 place-items-center rounded-full bg-solid text-on-solid transition-transform duration-300 ease-settle group-hover:translate-x-0.5"><ArrowRight className="size-3.5" strokeWidth={2.25} aria-hidden="true" /></span>}
            </span>
            <span className="mt-0.5 block pr-8 text-sm text-mute">{s.note}</span>
          </>);
          const box = "group relative block h-full pt-4 pb-3";
          return <li key={s.name}>{now ? <Link to={s.to} state={s.state} viewTransition className={box}>{body}</Link> : <div className={box}>{body}</div>}</li>;
        })}
      </ol>
      {next < 0 && <p className="mt-3 text-mute">Next: read the <Link className="link" to="/incidents">incidents</Link>, <Link className="link" to="/validation">run the live checks</Link>, or <Link className="link" to="/test">connect a real folder</Link>.</p>}
      {reset.error && <div className="mt-4"><Notice>{reset.error.message}</Notice></div>}
    </section>
  );
}
