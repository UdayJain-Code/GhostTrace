import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Download, Folder, Inbox, Send } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, type DocumentDetail, type Excerpt, type PageWord } from "../api";
import { GhostPage } from "../components/GhostPage";
import { PagePicker, type Range } from "../components/PagePicker";
import { CopyButton, LoadState, Notice, PageHead, Redacted, Segmented, WithCodes } from "../components/ui";
import { toggleLamp, useLamp } from "../lamp";
import { fileSize, when } from "../lib";

export function DocumentPage() {
  const { id = "" } = useParams();
  const query = useQuery({ queryKey: ["document", id], queryFn: () => api<DocumentDetail>(`/documents/${id}`) });
  if (!query.data) return <LoadState query={query} />;
  return <Detail key={id} doc={query.data} />;
}

function Detail({ doc }: { doc: DocumentDetail }) {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [range, setRange] = useState<Range | null>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const side = useRef<HTMLDivElement>(null);
  const words = useQuery({
    queryKey: ["page", doc.id, page], enabled: doc.is_owner && doc.has_text, staleTime: Infinity,
    queryFn: () => api<{ words: PageWord[] }>(`/documents/${doc.id}/pages/${page}`).then((r) => r.words),
  });
  const refresh = () => {
    for (const k of ["document", "documents", "overview", "audit"]) client.invalidateQueries({ queryKey: [k] });
  };
  const select = (r: Range | null) => {
    setRange(r);
    setFresh(null);
    if (r && window.innerWidth < 1024) setTimeout(() => side.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  };
  const map = doc.page_maps[page - 1];
  const here = doc.excerpts.filter((e) => e.page === page);

  return (
    <>
      <Link to="/documents" viewTransition className="mb-3 -ml-1 inline-flex items-center gap-1 text-sm font-semibold text-mute hover:text-ink"><ChevronLeft className="size-4" />Documents</Link>
      <PageHead title={doc.title} actions={doc.is_owner && doc.marked && (
        <a className="btn btn-main" href={`/api/documents/${doc.id}/download`} download><Download className="size-4" />Download marked copy</a>
      )}>
        {doc.is_owner ? doc.has_text ? "Tap a sentence on the page to mark it, or drag across words for an exact passage."
          : "This PDF has no readable text, so lines can't be marked. Unchanged copies of the whole file are still detected."
          : `Owned by ${doc.owner}. You see the layout and marked positions only.`}
      </PageHead>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-10">
        <div>
          {/* The ghost page is there first; the real page settles in over it. */}
          <div className="relative self-start" style={{ viewTransitionName: `page-${doc.id}` }}>
            <GhostPage map={map} marked={here.filter((e) => e.active).flatMap((e) => e.rects)} label={`Layout of page ${page}`} className="w-full" />
            {doc.is_owner && words.data && (
              <div key={page} className="absolute inset-0"><PagePicker image={`/api/documents/${doc.id}/pages/${page}/image`} map={map} words={words.data} excerpts={here} range={range} onSelect={select} title={doc.title} fresh={fresh} /></div>
            )}
            {doc.is_owner && !doc.has_text && <img src={`/api/documents/${doc.id}/pages/${page}/image`} alt={`Page ${page} of ${doc.title}`} className="absolute inset-0 w-full bg-(--paper)" />}
          </div>
          {words.error && <div className="mt-3"><Notice>{words.error.message}</Notice></div>}
          {doc.page_count > 1 && (
            <div className="mt-4 flex items-center justify-center gap-3 text-sm font-medium text-ink">
              <button className="btn px-2.5!" aria-label="Previous page" disabled={page === 1} onClick={() => { setPage(page - 1); setRange(null); }}><ChevronLeft className="size-4" /></button>
              Page {page} of {doc.page_count}
              <button className="btn px-2.5!" aria-label="Next page" disabled={page === doc.page_count} onClick={() => { setPage(page + 1); setRange(null); }}><ChevronRight className="size-4" /></button>
            </div>
          )}
        </div>

        <div ref={side} className="grid scroll-mt-4 content-start gap-9">
          {range && words.data && (
            <MarkForm key={range.join()} doc={doc} page={page} range={range} words={words.data} onCancel={() => setRange(null)}
              onDone={(id) => { setRange(null); setFresh(id); refresh(); }} />
          )}
          <Lines doc={doc} fresh={fresh} onChange={refresh} />
          <Rules doc={doc} onChange={refresh} />
          <Files doc={doc} />
          {doc.is_owner && <Remove doc={doc} />}
        </div>
      </div>
    </>
  );
}

function MarkForm({ doc, page, range, words, onCancel, onDone }: {
  doc: DocumentDetail; page: number; range: Range; words: PageWord[]; onCancel: () => void; onDone: (id: string) => void;
}) {
  const chosen = words.slice(range[0], range[1] + 1).map((w) => w[0]);
  const tooLong = chosen.length > 80;
  const [hidden, setHidden] = useState<Set<number> | null>(null);
  const suggestion = useQuery({
    queryKey: ["redaction", doc.id, page, ...range], enabled: !tooLong, staleTime: Infinity,
    queryFn: () => api<{ hidden: number[] }>(`/documents/${doc.id}/redaction`, "POST", chosen),
  });
  useEffect(() => { if (suggestion.data) setHidden(new Set(suggestion.data.hidden)); }, [suggestion.data]);
  const mark = useMutation({
    mutationFn: () => api<{ id: string }>(`/documents/${doc.id}/excerpts`, "POST", { page, start: range[0], end: range[1], text: chosen.join(" "), hidden: [...(hidden ?? [])] }),
    onSuccess: (r) => onDone(r.id),
  });
  const toggle = (i: number) => setHidden((h) => { const next = new Set(h); if (!next.delete(i)) next.add(i); return next; });

  return (
    <section className="land rounded-[14px] bg-canvas p-5 shadow-[inset_0_0_0_1.5px_var(--mark)]">
      <h2>Mark this line</h2>
      {tooLong ? <p className="mt-2 text-mute">That's {chosen.length} words. Select 80 or fewer.</p> : (
        <>
          <p className="mt-1 text-sm text-mute">Tap words to hide them. Analysts only ever see the version with the black bars.</p>
          <p className="my-4 font-serif text-xl leading-[1.65] text-ink">
            {chosen.map((w, i) => {
              const off = hidden?.has(i) ?? false;
              return (
                <span key={i}>
                  <button type="button" aria-pressed={off} aria-label={`${off ? "Show" : "Hide"} ${w}`} onClick={() => toggle(i)}
                    className={`rounded-[2px] px-px py-0.5 leading-none transition-colors duration-200 ${off ? "bg-bar text-bar" : "hover:bg-sunken"}`}>{w}</button>{" "}
                </span>
              );
            })}
          </p>
          {hidden?.size === 0 && <p className="mb-3 text-sm font-semibold text-alert">Hide at least one word to continue.</p>}
        </>
      )}
      {mark.error && <div className="mb-3"><Notice>{mark.error.message}</Notice></div>}
      <div className="mt-2 flex gap-2">
        <button className="btn btn-main" disabled={tooLong || !hidden?.size || mark.isPending} onClick={() => mark.mutate()}>{mark.isPending ? "Marking" : "Mark line"}</button>
        <button className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </section>
  );
}

function Lines({ doc, fresh, onChange }: { doc: DocumentDetail; fresh: string | null; onChange: () => void }) {
  const lamp = useLamp();
  const [confirm, setConfirm] = useState<string | null>(null);
  const navigate = useNavigate();
  const revoke = useMutation({ mutationFn: (id: string) => api(`/documents/${doc.id}/excerpts/${id}/marker`, "DELETE"), onSuccess: () => { setConfirm(null); onChange(); } });
  const active = doc.excerpts.filter((e) => e.active).reverse(), old = doc.excerpts.filter((e) => !e.active);
  const line = (e: Excerpt) => e.marked_line ?? e.text ?? "";
  return (
    <section>
      <h2 className="mb-3">Marked lines</h2>
      {active.length === 0 && <p className="border-t border-line pt-3 text-mute">{doc.is_owner && doc.has_text ? "None yet. Select a sentence on the page to create the first marked copy." : "None."}</p>}
      <ul className="grid gap-3">
        {active.map((e) => (
          <li key={e.id} className={`panel p-5 ${e.id === fresh ? "land shadow-[inset_0_0_0_1.5px_var(--mark)]!" : ""}`}>
            {e.id === fresh && <p role="status" className="mb-2 text-sm font-medium text-mark">Line marked. The marked copy is ready to download.</p>}
            <p className="font-serif text-lg leading-snug text-ink">{e.text ? <WithCodes text={line(e)} ink="invisible" /> : <Redacted text={e.redacted} />}</p>
            {e.id === fresh && <p className="mt-2 text-sm">It carries this code twice: the one you see, and a copy in invisible ink. <button className="link" onClick={(ev) => toggleLamp(ev.currentTarget)}>{lamp ? "Back to daylight" : "Switch on the UV lamp"}</button>{lamp ? "." : " to see it."}</p>}
            {e.text && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <CopyButton text={line(e)} label="Copy marked line" />
                <button className="btn" onClick={() => navigate("/test", { state: { doc: doc.id, load: "marked", excerpt: e.id } })}><Send className="size-4" />Test it</button>
                {confirm === e.id ? (
                  <span className="flex items-center gap-2 text-sm">Revoke this marker?
                    <button className="font-semibold text-alert underline underline-offset-3" disabled={revoke.isPending} onClick={() => revoke.mutate(e.id)}>Revoke</button>
                    <button className="font-semibold underline underline-offset-3" onClick={() => setConfirm(null)}>Keep</button></span>
                ) : <button className="ml-auto text-sm font-semibold text-mute hover:text-ink" onClick={() => setConfirm(e.id)}>Revoke</button>}
              </div>
            )}
          </li>
        ))}
      </ul>
      {revoke.error && <div className="mt-3"><Notice>{revoke.error.message}</Notice></div>}
      {old.length > 0 && <p className="mt-3 text-sm text-mute">{old.length} revoked. Old copies that still carry {old.length === 1 ? "it" : "them"} are sent for review.</p>}
    </section>
  );
}

function Rules({ doc, onChange }: { doc: DocumentDetail; onChange: () => void }) {
  const save = useMutation({
    mutationFn: (p: { id: string; allowed: boolean }) => api(`/documents/${doc.id}/policies/${p.id}`, "PUT", { allowed: p.allowed }),
    onSuccess: onChange,
  });
  return (
    <section>
      <h2>Sharing rules</h2>
      <p className="mt-0.5 mb-3 text-sm text-mute">Where may this document appear? Without a rule, a match raises an alert.</p>
      <ul className="divide-y divide-line border-y border-line">
        {doc.policies.map((p) => {
          const Icon = p.kind === "INBOX" ? Inbox : Folder;
          const value = p.allowed === null ? null : p.allowed ? "yes" : "no";
          return (
            <li key={p.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2.5">
              <Icon className="size-[18px] text-mute" aria-hidden="true" />
              <span className="mr-auto font-medium text-ink">{p.name}{value === null && <span className="ml-2 text-sm font-normal text-mute">No rule yet</span>}</span>
              {doc.is_owner ? (
                <Segmented label={`Rule for ${p.name}`} value={value} onChange={(v) => save.mutate({ id: p.id, allowed: v === "yes" })}
                  options={[{ value: "yes", label: "Allowed" }, { value: "no", label: "Not allowed" }]} />
              ) : value && <span className="text-sm font-medium text-ink">{value === "yes" ? "Allowed" : "Not allowed"}</span>}
            </li>
          );
        })}
      </ul>
      {save.error && <div className="mt-3"><Notice>{save.error.message}</Notice></div>}
    </section>
  );
}

function Remove({ doc }: { doc: DocumentDetail }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [asking, setAsking] = useState(false);
  const remove = useMutation({
    mutationFn: () => api(`/documents/${doc.id}`, "DELETE"),
    onSuccess: () => { navigate("/documents"); client.removeQueries({ queryKey: ["document", doc.id] }); for (const k of ["documents", "overview", "incidents", "incident", "audit"]) client.invalidateQueries({ queryKey: [k] }); },
  });
  return (
    <section className="border-t border-line pt-4 text-sm">
      {asking ? (
        <div className="grid gap-3">
          <p><span className="font-medium text-ink">Delete {doc.title}?</span> This erases its files and text for good, and copies already shared can no longer be traced to a file. Incidents and history stay, with redacted evidence.</p>
          <div className="flex gap-2"><button className="btn border-alert! text-alert!" disabled={remove.isPending} onClick={() => remove.mutate()}>{remove.isPending ? "Deleting" : "Delete document"}</button><button className="btn" onClick={() => setAsking(false)}>Keep it</button></div>
          {remove.error && <Notice>{remove.error.message}</Notice>}
        </div>
      ) : <button className="font-semibold text-mute hover:text-ink" onClick={() => setAsking(true)}>Delete this document</button>}
    </section>
  );
}

function Files({ doc }: { doc: DocumentDetail }) {
  const rows = [["Original", doc.original, "original"], ["Marked copy", doc.marked, "marked"]] as const;
  return (
    <section>
      <h2>File fingerprints</h2>
      <p className="mt-0.5 mb-3 text-sm text-mute">SHA-256 of each registered file. A renamed copy has the same one.</p>
      <dl className="grid gap-4 border-t border-line pt-3">
        {rows.map(([name, file, kind]) => file && (
          <div key={kind}>
            <dt className="flex justify-between text-sm"><span className="font-medium text-ink">{name}</span>
              <span className="text-mute">{fileSize(file.size)}, {when(file.created_at)}</span></dt>
            <dd className="mt-1 font-mono text-[12px] tracking-tight break-all text-body">{file.sha256}</dd>
            {doc.is_owner && kind === "original" && <a className="link text-sm" href={`/api/documents/${doc.id}/download?kind=original`} download>Download original</a>}
          </div>
        ))}
      </dl>
    </section>
  );
}
