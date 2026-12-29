import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Folder, Inbox } from "lucide-react";
import { Link } from "react-router";
import { api, type Overview, type User } from "../api";
import { DocLink } from "../components/DocLink";
import { GhostPage } from "../components/GhostPage";
import { Guide } from "../components/Guide";
import { type Thread, Threads } from "../components/Threads";
import { LoadState, PageHead, Redacted, StatusTag } from "../components/ui";
import { describe, plural, subject, when } from "../lib";

const SHOWN = 5;

export function OverviewPage({ user, demo }: { user: User; demo: boolean }) {
  const query = useQuery({ queryKey: ["overview"], queryFn: () => api<Overview>("/overview") });
  const data = query.data;
  if (!data) return <LoadState query={query} />;

  const open = data.open_incidents, alerts = data.flows.filter((f) => f.decision === "ALERT").reduce((n, f) => n + f.count, 0);
  const allowed = data.flows.filter((f) => f.decision === "LOG_ONLY").reduce((n, f) => n + f.count, 0);
  const title = open ? `${plural(open, "incident")} ${open === 1 ? "needs" : "need"} a look` : "Nothing needs a look right now";
  const documents = data.documents.slice(0, SHOWN);
  const threads: Thread[] = data.flows.filter((f) => f.decision !== "REVIEW" && documents.some((d) => d.id === f.document_id)).map((f) => ({
    from: `doc-${f.document_id}`, to: `dest-${f.destination_id}`, tone: f.decision === "ALERT" ? "alert" : "allowed",
    width: Math.min(1.25 + f.count * 0.35, 4), label: String(f.count),
    offset: data.flows.some((o) => o !== f && o.document_id === f.document_id && o.decision !== f.decision) ? (f.decision === "ALERT" ? -13 : 13) : 0,
  }));

  return (
    <>
      <PageHead title={title} actions={user.role === "OWNER" && <>
        <Link to="/test" viewTransition className="btn">Send a test message</Link>
        <Link to="/documents?register" className="btn btn-main">Register a document</Link>
      </>}>
        {plural(data.documents.length, "document")} registered. {plural(alerts, "share")} not allowed, {allowed} allowed
        {data.reviewing_incidents > 0 && `, ${plural(data.reviewing_incidents, "incident")} in review`}.
      </PageHead>

      {demo && user.role === "OWNER" && <Guide data={data} />}

      <section aria-label="Where registered documents have turned up" className="mb-14">
        {documents.length === 0 ? (
          <div className="rounded-2xl bg-canvas py-16 text-center">
            <h2>No documents yet</h2>
            <p className="mt-1 text-mute">{user.role === "OWNER" ? "Register one and mark the lines you'd hate to see forwarded." : "They appear here once an owner registers them."}</p>
          </div>
        ) : (
          <div className="rounded-2xl bg-canvas p-5 sm:p-8">
            <div className="mb-7 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
              <h2>Where documents have turned up</h2>
              <p className="flex gap-5 text-sm text-mute">
                <span className="inline-flex items-center gap-2"><span className="h-0.5 w-4 rounded bg-alert" />Not allowed</span>
                <span className="inline-flex items-center gap-2"><span className="h-0.5 w-4 rounded bg-(--allowed)" />Allowed</span>
              </p>
            </div>
            <Threads links={threads}>
              <div className="grid grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] gap-x-[22%] sm:gap-x-[26%]">
                <ul className="grid content-center gap-6">
                  {documents.map((d) => (
                    <li key={d.id}>
                      <DocLink id={d.id} data-anchor={`doc-${d.id}`} className="group flex w-fit flex-col gap-2 rounded-md pr-1 sm:flex-row sm:items-center sm:gap-4 sm:pr-2">
                        <GhostPage map={d.page_map} marked={d.marked_rects} morph={`page-${d.id}`} label={`Layout of ${d.title}`} className="w-14 shrink-0 transition-transform duration-300 ease-settle group-hover:-translate-y-0.5 sm:w-[60px]" />
                        <span className="min-w-0">
                          <span className="block leading-snug font-medium text-ink">{d.title}</span>
                          <span className="text-sm text-mute">{d.markers ? `${plural(d.markers, "marked line")}` : "No marked lines"}</span>
                        </span>
                      </DocLink>
                    </li>
                  ))}
                </ul>
                <ul className="grid content-center gap-12">
                  {data.destinations.map((d) => {
                    const Icon = d.kind === "INBOX" ? Inbox : Folder;
                    return (
                      <li key={d.id} data-anchor={`dest-${d.id}`} className="flex flex-col gap-1.5 pl-2 sm:flex-row sm:items-center sm:gap-3">
                        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-surface text-ink shadow-[0_0_0_1px_var(--line-strong)]"><Icon className="size-[17px]" strokeWidth={1.75} aria-hidden="true" /></span>
                        <span className="font-medium text-ink">{d.name}</span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            </Threads>
            {data.documents.length > SHOWN && <p className="mt-6 text-sm"><Link className="link" to="/documents" viewTransition>See all {data.documents.length} documents</Link></p>}
          </div>
        )}
      </section>

      <div className="grid gap-12 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-16">
        <section>
          <div className="mb-2 flex items-baseline justify-between"><h2>Unresolved incidents</h2><Link className="text-sm text-mute hover:text-ink" to="/incidents" viewTransition>All incidents</Link></div>
          {data.incidents.length === 0 ? <p className="border-t border-line pt-4 text-mute">None. Shares that break an owner's rule show up here.</p> : (
            <ul className="divide-y divide-line border-t border-line">
              {data.incidents.map((i) => (
                <li key={i.id}>
                  <Link to={`/incidents/${i.id}`} className="group flex items-start gap-5 py-4">
                    <span className="min-w-0 flex-1">
                      <span className="block text-[1.1875rem] leading-snug text-ink"><Redacted text={i.evidence} /></span>
                      <span className="mt-1.5 block text-sm text-mute">{i.document.title}, found in {i.destination.name}. {when(i.created_at)}</span>
                    </span>
                    <span className="flex items-center gap-3 pt-0.5"><StatusTag status={i.status} /><ArrowRight className="size-4 text-mute transition-transform duration-300 ease-settle group-hover:translate-x-1 group-hover:text-ink" aria-hidden="true" /></span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section>
          <div className="mb-2 flex items-baseline justify-between"><h2>Recent activity</h2><Link className="text-sm text-mute hover:text-ink" to="/audit" viewTransition>Full history</Link></div>
          <ol className="divide-y divide-line border-t border-line">
            {data.activity.map((a) => (
              <li key={a.id} className="py-3 text-sm">
                <span className="font-medium text-ink">{subject(a)}</span> {describe(a)}
                <time className="block text-xs text-mute" dateTime={a.created_at}>{when(a.created_at)}</time>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </>
  );
}
