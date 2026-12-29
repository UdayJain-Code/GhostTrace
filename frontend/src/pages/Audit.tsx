import { keepPreviousData, useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { api, type AuditRow, type Destination, type DocumentCard, type VerifyResult } from "../api";
import { CopyButton, LoadState, Notice, PageHead, Redacted } from "../components/ui";
import { describe, plural, subject, utc, when } from "../lib";

export function Audit() {
  const [doc, setDoc] = useState("");
  const [dest, setDest] = useState("");
  const docs = useQuery({ queryKey: ["documents"], queryFn: () => api<DocumentCard[]>("/documents") });
  const dests = useQuery({ queryKey: ["destinations"], queryFn: () => api<Destination[]>("/destinations") });
  const query = useInfiniteQuery({
    queryKey: ["audit", doc, dest], initialPageParam: 0, placeholderData: keepPreviousData,
    queryFn: ({ pageParam }) => {
      const p = new URLSearchParams();
      if (doc) p.set("document_id", doc);
      if (dest) p.set("destination_id", dest);
      if (pageParam) p.set("before", String(pageParam));
      return api<{ events: AuditRow[]; more: boolean }>(`/audit?${p}`);
    },
    getNextPageParam: (last) => (last.more ? last.events.at(-1)!.seq : undefined),
  });
  const verify = useMutation({ mutationFn: () => api<VerifyResult>("/audit/verify", "POST") });
  const rows = query.data?.pages.flatMap((p) => p.events) ?? [];
  const result = verify.data;

  return (
    <>
      <PageHead title="Audit history" actions={<button className="btn btn-main" disabled={verify.isPending} onClick={() => verify.mutate()}>{verify.isPending ? "Checking" : "Check for tampering"}</button>}>
        Every entry is sealed with a fingerprint that also covers the entry before it, so changing an old one breaks the chain.
      </PageHead>
      {verify.error && <div className="mb-5"><Notice>{verify.error.message}</Notice></div>}
      {result && (
        <div role="status" className={`mb-6 flex flex-wrap items-center gap-x-4 gap-y-3 land rounded-2xl px-5 py-4 ${result.intact ? "bg-canvas text-ink" : "bg-alert-tint text-ink"}`}>
          {result.intact ? <ShieldCheck className="size-6 text-ink" /> : <ShieldAlert className="size-6 text-alert" />}
          <div className="min-w-0 flex-1 basis-64">
            <p className="text-lg font-semibold">{result.intact ? `All ${plural(result.checked, "entry", "entries")} are intact` : `Entry ${result.broken_seq} was altered`}</p>
            <p className="text-sm">{result.intact ? "Keep the latest fingerprint somewhere else. It exposes a rewrite of the whole history." : "This entry or its link no longer matches its fingerprint. Don't rely on it or anything after it."}</p>
          </div>
          {result.head && <CopyButton text={result.head} label="Copy latest fingerprint" />}
        </div>
      )}
      <div className="mb-6 flex flex-wrap gap-3">
        <select aria-label="Filter by document" className="field w-auto! max-w-full" value={doc} onChange={(e) => setDoc(e.target.value)}><option value="">All documents</option>{docs.data?.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}</select>
        <select aria-label="Filter by destination" className="field w-auto! max-w-full" value={dest} onChange={(e) => setDest(e.target.value)}><option value="">All destinations</option>{dests.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>
      </div>
      <LoadState query={query} />
      {query.data && rows.length === 0 && <p className="border-t border-line pt-4 text-mute">No entries match these filters.</p>}
      <ol>
        {rows.map((a, i) => {
          const state = !result ? "" : result.intact || a.seq < result.broken_seq! ? "ok" : a.seq === result.broken_seq ? "bad" : "after";
          return (
            <li key={a.id} className="grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-4 sm:grid-cols-[1.25rem_minmax(0,1fr)_auto]">
              <div className="relative row-span-2 flex justify-center">
                {i < rows.length - 1 && <span className={`absolute top-4 bottom-[-1rem] w-0.5 ${state === "ok" ? "bg-ink" : "bg-line-strong"}`} />}
                <span key={verify.submittedAt} style={result ? { animationDelay: `${Math.min((rows.length - i) * 28, 900)}ms` } : undefined}
                  className={`relative mt-1.5 size-3.5 rounded-full border-[3px] ${state ? "check-node" : ""} ${state === "ok" ? "border-ink bg-ink" : state === "bad" ? "border-alert bg-alert" : "border-line-strong bg-surface"}`} />
              </div>
              <div className="pb-5">
                <p><span className="font-medium text-ink">{subject(a)}</span> {describe(a)}</p>
                {a.payload.excerpt && <p className="mt-0.5 text-ink"><Redacted text={String(a.payload.excerpt)} /></p>}
                {a.payload.reason && <p className="text-sm text-mute">{String(a.payload.reason)}</p>}
                {a.payload.via && <p className="text-sm text-mute">Reported by {String(a.payload.via)}</p>}
                {a.payload.note && <p className="text-sm text-mute">{String(a.payload.note)}</p>}
              </div>
              <div className="col-start-2 -mt-4 pb-5 text-sm text-mute sm:col-start-3 sm:row-start-1 sm:mt-0 sm:text-right">
                <time dateTime={a.created_at} title={utc(a.created_at)}>{when(a.created_at)}</time>
                <span className="code ml-3 sm:ml-0 sm:block" title={a.event_hash}>{a.seq}: {a.event_hash.slice(0, 10)}</span>
              </div>
            </li>
          );
        })}
      </ol>
      {query.hasNextPage && <button className="btn" disabled={query.isFetchingNextPage} onClick={() => query.fetchNextPage()}>Show older entries</button>}
    </>
  );
}
