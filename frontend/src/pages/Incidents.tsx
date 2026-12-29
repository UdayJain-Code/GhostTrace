import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, type IncidentDetail, type IncidentRow, type Status, type User } from "../api";
import { GhostPage } from "../components/GhostPage";
import { LoadState, Modal, Notice, PageHead, Redacted, Segmented, StatusTag } from "../components/ui";
import { describe, matchName, plural, statusName, subject, utc, when } from "../lib";

type Filter = "ALL" | Status;

export function Incidents({ user }: { user: User }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<Filter>("ALL");
  const query = useQuery({ queryKey: ["incidents"], queryFn: () => api<IncidentRow[]>("/incidents") });
  const all = query.data ?? [];
  const rows = all.filter((i) => filter === "ALL" || i.status === filter);
  const count = (s: Filter) => (s === "ALL" ? all.length : all.filter((i) => i.status === s).length);
  return (
    <>
      <PageHead title="Incidents">Each one is a registered document that turned up somewhere its owner doesn't allow. It names the source, not the person responsible.</PageHead>
      <div className="mb-5">
        <Segmented label="Filter by status" value={filter} onChange={setFilter}
          options={(["ALL", "OPEN", "REVIEWING", "RESOLVED"] as Filter[]).map((s) => ({ value: s, label: <>{s === "ALL" ? "All" : statusName[s]}<span className="font-normal text-mute">{count(s)}</span></> }))} />
      </div>
      <LoadState query={query} />
      {query.data && rows.length === 0 && (
        <div className="border-y border-line py-14 text-center"><h2>{all.length ? "None with this status" : "No incidents"}</h2>
          <p className="mt-1 text-mute">{all.length ? "Choose another filter to see the rest." : "To see one, send a marked line to a destination that isn't allowed."}</p>
          {!all.length && <Link className="btn mt-4" to="/test">Send a test message</Link>}</div>
      )}
      <ul className="divide-y divide-line border-t border-line">
        {rows.map((i) => (
          <li key={i.id}>
            <Link to={`/incidents/${i.id}`} className="-mx-3 grid grid-cols-[2.25rem_minmax(0,1fr)] items-start gap-x-3 gap-y-1 rounded-lg px-3 py-4 hover:bg-canvas sm:grid-cols-[2.25rem_minmax(0,1fr)_auto]">
              <span className="pt-0.5 text-[1.1875rem] text-mute tabular-nums">{i.number}</span>
              <div>
                <p className="text-lg leading-snug text-ink"><Redacted text={i.evidence} /></p>
                <p className="mt-1 text-sm"><span className="font-medium text-ink">{i.document.title}</span> in {i.destination.name}. {matchName[i.match_type]}.</p>
              </div>
              <div className="col-start-2 flex items-center gap-4 sm:col-start-3 sm:flex-col sm:items-end sm:gap-1">
                <StatusTag status={i.status} /><span className="text-sm text-mute">{when(i.created_at)}</span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
      {id && <Modal drawer label="Incident details" onClose={() => navigate("/incidents")}><Drawer id={id} user={user} /></Modal>}
    </>
  );
}

function Drawer({ id, user }: { id: string; user: User }) {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["incident", id], queryFn: () => api<IncidentDetail>(`/incidents/${id}`) });
  const [resolving, setResolving] = useState(false);
  const [note, setNote] = useState("");
  const update = useMutation({
    mutationFn: (body: object) => api<IncidentDetail>(`/incidents/${id}`, "PATCH", body),
    onSuccess: (d) => { client.setQueryData(["incident", id], d); setResolving(false); setNote(""); for (const k of ["incidents", "overview", "audit"]) client.invalidateQueries({ queryKey: [k] }); },
  });
  if (!query.data) return <div className="p-8 pt-16"><LoadState query={query} /></div>;
  const i = query.data, lead = i.detections[0];
  const facts: [string, React.ReactNode][] = [
    ["Source", i.document.deleted ? `${i.document.title} (deleted since)` : <Link className="link" to={`/documents/${i.document.id}`}>{i.document.title}</Link>],
    ["Found in", i.destination.name],
    ["Time", utc(i.created_at)],
    ["Sent by", i.actor_ref ? `${i.actor_ref} (as reported, not verified)` : "Not recorded"],
    ["Reviewer", i.assignee ?? "Nobody yet"],
  ];
  return (
    <div className="grid gap-7 p-5 pb-10 sm:p-8">
      <header className="pr-12">
        <StatusTag status={i.status} />
        <h1 className="mt-1.5 text-2xl!">Incident {i.number}</h1>
        <p className="mt-1.5 text-lg leading-snug">{lead.reason}</p>
      </header>

      <div className="grid gap-2 border-y border-line py-4">
        <div className="flex flex-wrap gap-2">
          {i.status === "OPEN" && <button className="btn btn-main" disabled={update.isPending} onClick={() => update.mutate({ status: "REVIEWING" })}>Start review</button>}
          {i.status !== "RESOLVED" && !resolving && <button className={`btn ${i.status === "REVIEWING" ? "btn-main" : ""}`} onClick={() => setResolving(true)}>Resolve</button>}
          {i.status === "RESOLVED" && <button className="btn" disabled={update.isPending} onClick={() => update.mutate({ status: "REVIEWING" })}>Reopen for review</button>}
          {!i.restriction_requested_at && i.status !== "RESOLVED" && <button className="btn" disabled={update.isPending} onClick={() => update.mutate({ request_restriction: true })}>Request access restriction</button>}
          <a className="btn" href={`/api/incidents/${id}/report`} download onClick={() => setTimeout(() => client.invalidateQueries({ queryKey: ["incident", id] }), 1500)}><Download className="size-4" />Report</a>
        </div>
        {resolving && (
          <form className="mt-2 grid gap-3" onSubmit={(e) => { e.preventDefault(); update.mutate({ status: "RESOLVED", note }); }}>
            <label><span className="label">What was done?</span><textarea className="field min-h-20" value={note} maxLength={500} autoFocus onChange={(e) => setNote(e.target.value)} placeholder="The inbox admin deleted the message." /></label>
            <div className="flex gap-2"><button className="btn btn-main" disabled={update.isPending}>Resolve incident</button><button type="button" className="btn" onClick={() => setResolving(false)}>Cancel</button></div>
          </form>
        )}
        {i.restriction_requested_at && <p className="text-sm text-mute">Restriction requested {when(i.restriction_requested_at)}. This records the request. Whoever runs {i.destination.name} still has to act on it.</p>}
        {i.resolution_note && <p className="text-sm"><span className="font-medium text-ink">Resolution:</span> {i.resolution_note}</p>}
        {update.error && <Notice>{update.error.message}</Notice>}
      </div>

      <section>
        <h2 className="mb-3">Evidence</h2>
        <div className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-start gap-5 sm:grid-cols-[9.5rem_minmax(0,1fr)]">
          <GhostPage map={lead.page_map} marked={lead.rects} whole={!lead.rects} tone="alert" label={`Position in ${i.document.title}, page ${lead.page}`} className="w-full" />
          <div className="grid gap-4">
            {i.detections.map((d) => (
              <div key={d.id}>
                <p className="text-xl leading-snug text-ink"><Redacted text={d.evidence} /></p>
                <p className="mt-1.5 text-sm text-mute">{d.carrier === "HIDDEN" ? "Hidden mark; the visible code had been deleted" : matchName[d.match_type]}{d.rects && `, page ${d.page}`}{d.matched_filename && <>, shared as <span className="font-semibold [overflow-wrap:anywhere] text-ink">{d.matched_filename}</span></>}</p>
              </div>
            ))}
            <p className="text-sm">{lead.match_type === "MARKER" ? "The marker proves the code was in the message. It doesn't prove the words around it are unchanged." : "The shared file is identical to a registered one, whatever it was called."}</p>
          </div>
        </div>
        {user.role === "ANALYST" && <p className="mt-3 text-sm text-mute">Hidden words are visible only to the document's owner.</p>}
      </section>

      <dl className="grid grid-cols-[6.5rem_minmax(0,1fr)] gap-x-4 gap-y-2 border-t border-line pt-5 text-sm">
        {facts.map(([k, v]) => <div key={k} className="contents"><dt className="text-mute">{k}</dt><dd className="font-medium break-words text-ink">{v}</dd></div>)}
        <dt className="text-mute">Rule then</dt><dd className="font-medium text-ink">{{ none: "No rule set", allowed: "Allowed", "not allowed": "Not allowed" }[lead.policy.rule] ?? lead.policy.rule}<span className="block font-normal text-mute">Saved with the incident. Later rule changes don't alter it.</span></dd>
      </dl>

      <section>
        <h2 className="mb-2">{plural(i.history.length, "recorded step")}</h2>
        <ol className="divide-y divide-line border-t border-line text-sm">
          {i.history.map((h) => <li key={h.id} className="py-2.5"><span className="font-medium text-ink">{subject(h)}</span> {describe(h)}<time className="block text-xs text-mute" dateTime={h.created_at}>{when(h.created_at)}</time></li>)}
        </ol>
      </section>
    </div>
  );
}
