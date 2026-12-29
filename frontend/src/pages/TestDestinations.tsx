import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileText, Folder, Inbox, Minus, Paperclip, Plus, Search, Send, TriangleAlert, X } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { api, type Candidate, type Destination, type Detection, type DocumentCard, type DocumentDetail, fetchFile, type IngestResult, type RecentEvent, type User } from "../api";
import { Connections } from "../components/Connections";
import { GhostPage, NoPage } from "../components/GhostPage";
import { Threads } from "../components/Threads";
import { Signature } from "../components/Signature";
import { DecisionTag, LoadState, Modal, Notice, PageHead, Redacted, Segmented, WithCodes } from "../components/ui";
import { barsIn, hasHidden, hasVisible, matchName, plural, when, withoutHidden, withoutVisible } from "../lib";

type Case = "marked" | "stripped" | "renamed" | "retyped" | "unrelated";
interface Message { from: string; text: string; file: File | null }
const EMPTY: Message = { from: "intern@team.example", text: "", file: null };
const CASES: [Case, string][] = [["marked", "Marked line"], ["stripped", "Visible code deleted"], ["renamed", "Renamed original"], ["retyped", "Line retyped by hand"], ["unrelated", "Unrelated message"]];

export function TestDestinations({ user }: { user: User }) {
  const query = useQuery({ queryKey: ["destinations"], queryFn: () => api<Destination[]>("/destinations") });
  const [target, setTarget] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState<Message>(EMPTY);
  const [results, setResults] = useState<IngestResult[]>([]);
  const [shown, setShown] = useState(0);
  const client = useQueryClient();
  const top = useRef<HTMLDivElement>(null);

  const send = useMutation({
    mutationFn: (destination: string) => {
      const body = new FormData();
      body.set("destination_id", destination);
      body.set("external_event_id", crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`);
      body.set("text", message.text);
      body.set("actor_ref", message.from);
      if (message.file) body.set("attachment", message.file);
      return api<IngestResult>("/monitoring/ingest", "POST", body);
    },
    onSuccess: (result) => {
      setResults((r) => { const rest = r.filter((x) => x.destination.id !== result.destination.id); setShown(rest.length); return [...rest, result]; });
      setTarget(result.destination.id);
      for (const k of ["overview", "incidents", "audit", "events"]) client.invalidateQueries({ queryKey: [k] });
      top.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    },
  });
  if (!query.data) return <LoadState query={query} />;
  const destinations = query.data;
  const current = destinations.find((d) => d.id === target) ?? destinations[0];
  const reset = () => { setResults([]); setMessage(EMPTY); send.reset(); };

  return (
    <>
      <PageHead title="Destinations" actions={user.role === "OWNER" && <button className="btn" onClick={() => setAdding(true)}><Plus className="size-4" />Add destination</button>}>
        Send a test message to see a decision, or connect a real folder or mailbox. Messages are checked, then discarded.
      </PageHead>
      <div ref={top} className="scroll-mt-6" data-trace={results.length || send.isPending ? "" : undefined} />
      {!current ? <p>No destinations yet. An owner can add one.</p> : results.length === 0 ? (
        <Composer user={user} destinations={destinations} current={current} onTarget={setTarget} message={message} setMessage={setMessage}
          busy={send.isPending} error={send.error} onSend={() => send.mutate(current.id)} />
      ) : (
        <Trace message={message} results={results} shown={shown} setShown={setShown} destinations={destinations}
          busy={send.isPending} error={send.error} onAlso={(id) => send.mutate(id)} onReset={reset} />
      )}
      {adding && <AddDestination onClose={() => setAdding(false)} onAdded={setTarget} />}
    </>
  );
}

function DestinationName({ d }: { d: Destination }) {
  const Icon = d.kind === "INBOX" ? Inbox : Folder;
  return <><Icon className="size-4" strokeWidth={1.75} aria-hidden="true" />{d.name}</>;
}

function Composer({ user, destinations, current, onTarget, message, setMessage, busy, error, onSend }: {
  user: User; destinations: Destination[]; current: Destination; onTarget: (id: string) => void; message: Message;
  setMessage: (m: Message) => void; busy: boolean; error: Error | null; onSend: () => void;
}) {
  const change = (part: Partial<Message>) => setMessage({ ...message, ...part });
  const submit = (e: FormEvent) => { e.preventDefault(); onSend(); };
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
      <form onSubmit={submit} className="panel self-start overflow-hidden">
        <div className="border-b border-line p-4 sm:px-6">
          <Segmented label="Send to" value={current.id} onChange={onTarget} options={destinations.map((d) => ({ value: d.id, label: <DestinationName d={d} /> }))} />
        </div>
        <div className="grid gap-4 p-4 sm:p-6">
          <label><span className="label">From</span><input className="field" value={message.from} maxLength={120} onChange={(e) => change({ from: e.target.value })} /></label>
          <label><span className="label">Message</span>
            <textarea className="field min-h-36 resize-y font-serif text-[1.25rem]! leading-relaxed" value={message.text} maxLength={50000}
              placeholder="Paste a line copied from a marked PDF" onChange={(e) => change({ text: e.target.value })} />
            {hasHidden(message.text) && !hasVisible(message.text) && <span role="status" className="mt-2.5 flex items-center gap-3 text-sm text-mark"><Signature bars={barsIn(message.text)!} animate className="h-3 w-24 shrink-0" />No code to see, but this text still carries a hidden mark.</span>}</label>
          <div className="flex flex-wrap items-center gap-3">
            {message.file ? (
              <span className="inline-flex max-w-full items-center gap-2 rounded-full bg-sunken py-1 pr-1 pl-3.5 text-sm font-medium text-ink">
                <FileText className="size-4 shrink-0" /><span className="truncate">{message.file.name}</span>
                <button type="button" aria-label="Remove attachment" className="grid size-8 place-items-center rounded-full hover:bg-surface" onClick={() => change({ file: null })}><X className="size-4" /></button>
              </span>
            ) : (
              <label className="btn cursor-pointer focus-within:outline-2 focus-within:outline-mark"><Paperclip className="size-4" />Attach a file
                <input type="file" className="sr-only" onChange={(e) => change({ file: e.target.files?.[0] ?? null })} /></label>
            )}
            <button className="btn btn-main ml-auto" disabled={busy || (!message.text.trim() && !message.file)}><Send className="size-4" />{busy ? "Checking" : `Send to ${current.name}`}</button>
          </div>
          {error && <Notice>{error.message}</Notice>}
        </div>
      </form>
      <div className="grid content-start gap-9">
        {user.role === "OWNER" && <Cases onLoad={(m) => change(m)} />}
        <Connections destination={current} user={user} />
        <Recent destination={current} />
      </div>
    </div>
  );
}

/** Fills the composer with one of the pitch's validation cases, using a real registered document. */
function Cases({ onLoad }: { onLoad: (m: Partial<Message>) => void }) {
  const state = useLocation().state as { doc?: string; excerpt?: string; load?: Case } | null;
  const navigate = useNavigate();
  const docs = useQuery({ queryKey: ["documents"], queryFn: () => api<DocumentCard[]>("/documents") });
  const usable = docs.data?.filter((d) => d.markers > 0) ?? [];
  const [picked, setPicked] = useState(state?.doc);
  const id = usable.find((d) => d.id === picked)?.id ?? usable[0]?.id;
  const load = useMutation({
    mutationFn: async ({ kind, excerpt, from = id }: { kind: Case; excerpt?: string; from?: string }): Promise<Partial<Message>> => {
      if (kind === "unrelated") return { text: "Lunch is at one today. Bring your ID card.", file: null };
      if (kind === "renamed") return { text: "See attached.", file: await fetchFile(`/documents/${from}/download?kind=original`, "lunch_menu.pdf") };
      const doc = await api<DocumentDetail>(`/documents/${from}`);
      const active = doc.excerpts.filter((e) => e.active);
      const line = active.find((e) => e.id === excerpt) ?? active[active.length - 1];
      const marked = line.marked_line ?? "";
      return { text: { marked, stripped: withoutVisible(marked), retyped: withoutHidden(withoutVisible(marked)) }[kind], file: null };
    },
    onSuccess: onLoad,
  });
  const started = useRef(false);
  useEffect(() => {  // arriving from "Test it": load that exact line, whatever the cached list says
    if (!state?.load || started.current) return;
    started.current = true;
    load.mutate({ kind: state.load, excerpt: state.excerpt, from: state.doc });
    navigate(".", { replace: true, state: null });  // once only, so the next message starts empty
  }, [state, load, navigate]);

  return (
    <section>
      <h2>Load a test case</h2>
      {docs.data && usable.length === 0 ? <p className="mt-1 text-mute">Mark a line in a document first. <Link className="link" to="/documents">Go to documents</Link></p> : (
        <>
          <p className="mt-0.5 mb-3 text-sm text-mute">Fills in the message for you. You still press Send.</p>
          <select aria-label="Document to test with" className="field mb-2.5" value={id ?? ""} onChange={(e) => setPicked(e.target.value)}>
            {usable.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
          </select>
          <div className="grid grid-cols-2 gap-2 [&>:last-child]:col-span-2">
            {CASES.map(([kind, name]) => <button key={kind} type="button" className="btn h-auto! rounded-xl! py-2.5 whitespace-normal!" disabled={!id || load.isPending} onClick={() => load.mutate({ kind })}>{name}</button>)}
          </div>
          {load.error && <div className="mt-3"><Notice>{load.error.message}</Notice></div>}
        </>
      )}
    </section>
  );
}

function Recent({ destination }: { destination: Destination }) {
  const query = useQuery({ queryKey: ["events", destination.id], queryFn: () => api<RecentEvent[]>(`/monitoring/events?destination_id=${destination.id}`), refetchInterval: 4000 });
  return (
    <section>
      <h2 className="mb-2">Recently in {destination.name}</h2>
      <ul className="divide-y divide-line border-t border-line">
        {query.data?.length === 0 && <li className="pt-3 text-mute">Nothing has been sent here yet.</li>}
        {query.data?.slice(0, 5).map((e) => (
          <li key={e.id} className="flex items-start justify-between gap-3 py-2.5 text-sm">
            <span className="min-w-0"><span className="block truncate font-medium text-ink">{e.decisions[0]?.title ?? "No registered source"}</span>
              <span className="text-xs text-mute">{e.actor_ref && `${e.actor_ref}, `}{when(e.received_at)}</span></span>
            {e.decisions[0] && <DecisionTag decision={e.decisions.find((d) => d.decision === "ALERT")?.decision ?? e.decisions[0].decision} />}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Trace({ message, results, shown, setShown, destinations, busy, error, onAlso, onReset }: {
  message: Message; results: IngestResult[]; shown: number; setShown: (i: number) => void; destinations: Destination[];
  busy: boolean; error: Error | null; onAlso: (id: string) => void; onReset: () => void;
}) {
  const result = results[shown];
  const [index, setIndex] = useState(0);
  useEffect(() => setIndex(0), [result.id]);
  const match: Detection | undefined = result.detections[index] ?? result.detections[0];
  const alert = match?.decision === "ALERT";
  const untried = destinations.filter((d) => !results.some((r) => r.destination.id === d.id));
  const byFile = match?.match_type === "FILE_HASH" || (!!message.file && !hasVisible(message.text) && !hasHidden(message.text));

  return (
    <Threads key={result.id + index} trace delay={420} links={match ? [{ from: "leak", to: "source", tone: alert ? "alert" : "allowed", width: 2.5 }] : []}>
      <div className="grid items-center gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-24">
        <div className="contents lg:grid lg:gap-7">
          <article className="relative order-2 rounded-2xl bg-canvas p-5 sm:p-7 lg:order-none" aria-label="The message you sent">
            <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-sm text-mute">
              <span className="min-w-0 truncate">From <span className="text-ink">{message.from || "unknown sender"}</span></span>
              <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-ink"><DestinationName d={result.destination} /></span>
            </div>
            {message.text && <p className="mt-5 font-serif text-[1.5rem] leading-[1.65] break-words whitespace-pre-wrap text-ink"><WithCodes text={message.text} anchor={byFile ? undefined : "leak"} delay={260} /></p>}
            {message.file && (
              <p className="mt-5"><span data-anchor={byFile ? "leak" : undefined} className={`inline-flex max-w-full items-center gap-2 rounded-full px-3.5 py-2 text-sm font-medium ${byFile && match ? "bg-mark-tint text-mark" : "bg-sunken text-ink"}`}>
                <FileText className="size-4 shrink-0" strokeWidth={1.75} /><span className="truncate">{message.file.name}</span></span></p>
            )}
            {match && <span className="sweep" aria-hidden="true" />}
          </article>
          <div className="order-1 divide-y divide-line lg:order-none" role="group" aria-label="Decision in each destination">
            {results.map((r, i) => <Verdict key={r.id} result={r} active={i === shown} single={results.length === 1} onPick={() => setShown(i)} />)}
          </div>
          {result.notes.map((n) => <Notice key={n} tone="plain">{n}</Notice>)}
          {error && <Notice>{error.message}</Notice>}
          <div key={result.id} className="land order-4 flex flex-wrap gap-2 lg:order-none" style={match ? { animationDelay: "1120ms" } : undefined}>
            {untried.slice(0, 2).map((d) => <button key={d.id} className="btn btn-main" disabled={busy} onClick={() => onAlso(d.id)}>Send the same message to {d.name}</button>)}
            <button className="btn" onClick={onReset}>Write a new message</button>
          </div>
        </div>

        {match ? (
          <figure className="order-3 mx-auto mt-10 w-full max-w-[300px] lg:order-none lg:mt-0 lg:max-w-[400px]">
            <GhostPage map={match.page_map} marked={match.rects} whole={!match.rects} tone={alert ? "alert" : "mark"} anchor="source" ignite={1050}
              label={`Layout of ${match.document.title}, page ${match.page}, with the source highlighted`} className="w-full" />
            <figcaption className="mt-5">
              <span className="text-lg font-semibold tracking-[-0.012em] text-ink">{match.document.title}</span>
              <span className="block text-sm text-mute">{match.rects ? `Page ${match.page} of ${match.page_count}` : "Whole file"}. {match.carrier === "HIDDEN" ? "Hidden mark" : matchName[match.match_type]}.</span>
              {match.carrier === "HIDDEN" && <span className="mt-2 block text-sm text-body">The visible code was deleted. The copy hidden inside the words gave the source away.</span>}
            </figcaption>
            {result.detections.length > 1 && (
              <label className="mt-4 block"><span className="label">{result.detections.length} matches in this message</span>
                <select className="field" value={index} onChange={(e) => setIndex(Number(e.target.value))}>
                  {result.detections.map((d, i) => <option key={d.id} value={i}>{d.document.title}: {d.rects ? `marker on page ${d.page}` : "whole file"}</option>)}
                </select></label>
            )}
          </figure>
        ) : <NoSource text={message.text} result={result} />}
      </div>
    </Threads>
  );
}

function Verdict({ result, active, single, onPick }: { result: IngestResult; active: boolean; single: boolean; onPick: () => void }) {
  const lead = result.detections.find((d) => d.decision === "ALERT") ?? result.detections[0];
  const incident = result.detections.find((d) => d.incident)?.incident;
  const title = !lead ? "No alert" : { ALERT: "Alert raised", LOG_ONLY: "Logged, no alert", REVIEW: "Sent for review" }[lead.decision];
  const reason = lead?.reason ?? (result.hidden_matches ? `${plural(result.hidden_matches, "match", "matches")} in documents that belong to another owner.`
    : result.unknown_tokens ? "It contains a code that was never issued here, so it doesn't match anything." : "It has no marker and no unchanged registered file.");
  const Icon = !lead ? Minus : lead.decision === "LOG_ONLY" ? Check : TriangleAlert;
  const alert = lead?.decision === "ALERT";
  return (
    <div className="land flex items-start gap-3.5 py-3 first:pt-0 last:pb-0" style={active ? { animationDelay: lead ? "980ms" : "0ms" } : undefined}>
      <span className={`mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ${alert ? "bg-alert text-surface" : "bg-sunken text-ink"}`}><Icon className="size-[15px]" strokeWidth={2.25} aria-hidden="true" /></span>
      <button type="button" disabled={single} onClick={onPick} className="min-w-0 flex-1 text-left disabled:cursor-default!" aria-pressed={single ? undefined : active}>
        <span role="status" className={`block text-xl font-semibold tracking-[-0.02em] ${alert ? "text-alert" : "text-ink"}`}>{title}<span className="font-normal text-mute"> in {result.destination.name}</span></span>
        <span className="mt-0.5 block text-sm">{reason}</span>
      </button>
      {incident && <Link className="link mt-1 text-sm whitespace-nowrap" to={`/incidents/${incident.id}`}>Open incident {incident.number}</Link>}
    </div>
  );
}

function NoSource({ text, result }: { text: string; result: IngestResult }) {
  const similar = useMutation({ mutationFn: () => api<{ candidates: Candidate[] }>("/monitoring/similar", "POST", { text }) });
  useEffect(() => similar.reset(), [result.id]);
  return (
    <div className="order-3 mx-auto w-full max-w-[400px] lg:order-none">
      {!similar.data ? (
        <div className="relative">
          <NoPage className="w-full" />
          <div className="absolute inset-0 grid content-center justify-items-center gap-3 p-10 text-center">
            <h2 className="text-xl">No source found</h2>
            <p className="text-mute">A line that was retyped or reworded carries no mark. That's the known blind spot.</p>
            {text.trim() && <button className="btn" disabled={similar.isPending} onClick={() => similar.mutate()}><Search className="size-4" />{similar.isPending ? "Looking" : "Look for similar text"}</button>}
          </div>
        </div>
      ) : (
        <section aria-live="polite">
          <h2 className="text-xl">{similar.data.candidates.length ? "Possible sources, unverified" : "No similar text either"}</h2>
          <p className="mt-1 text-mute">{similar.data.candidates.length ? "These lines read alike. That isn't proof, so no alert was raised." : "Nothing registered reads like this message."}</p>
          <ul className="mt-4 grid gap-3">
            {similar.data.candidates.map((c) => (
              <li key={c.document.id} className="rounded-xl border-[1.5px] border-dashed border-line-strong p-4">
                <p className="font-serif text-lg leading-snug text-ink"><Redacted text={c.evidence} /></p>
                <p className="mt-2 text-sm text-mute"><span className="font-medium text-ink">{c.document.title}</span>, page {c.page}. Similarity {c.score.toFixed(2)} of 1</p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {similar.error && <div className="mt-3"><Notice>{similar.error.message}</Notice></div>}
    </div>
  );
}

function AddDestination({ onClose, onAdded }: { onClose: () => void; onAdded: (id: string) => void }) {
  const client = useQueryClient();
  const [kind, setKind] = useState<"INBOX" | "FOLDER">("FOLDER");
  const add = useMutation({
    mutationFn: (name: string) => api<Destination>("/destinations", "POST", { name, kind }),
    onSuccess: (d) => { for (const k of ["destinations", "overview", "document", "audit"]) client.invalidateQueries({ queryKey: [k] }); onAdded(d.id); onClose(); },
  });
  return (
    <Modal onClose={onClose} label="Add a test destination">
      <form className="grid gap-5 p-6 sm:p-7" onSubmit={(e) => { e.preventDefault(); add.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
        <div className="pr-10"><h2 className="text-xl">Add a test destination</h2><p className="mt-1 text-mute">Documents have no rule for it until their owner sets one.</p></div>
        <label><span className="label">Name</span><input name="name" className="field" maxLength={80} required placeholder="Partner folder" /></label>
        <Segmented label="Type" value={kind} onChange={setKind} options={[{ value: "FOLDER", label: <><Folder className="size-4" />Folder</> }, { value: "INBOX", label: <><Inbox className="size-4" />Inbox</> }]} />
        {add.error && <Notice>{add.error.message}</Notice>}
        <button className="btn btn-main" disabled={add.isPending}>Add destination</button>
      </form>
    </Modal>
  );
}
