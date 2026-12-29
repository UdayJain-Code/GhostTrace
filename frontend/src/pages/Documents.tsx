import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { type DragEvent, type FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { api, type DocumentCard, type DocumentDetail, fetchFile, type User } from "../api";
import { DocLink } from "../components/DocLink";
import { GhostPage } from "../components/GhostPage";
import { LoadState, Modal, Notice, PageHead } from "../components/ui";
import { fileSize, plural, when } from "../lib";

export function Documents({ user }: { user: User }) {
  const query = useQuery({ queryKey: ["documents"], queryFn: () => api<DocumentCard[]>("/documents") });
  const [params, setParams] = useSearchParams();
  const owner = user.role === "OWNER";
  const register = () => setParams({ register: "" });
  return (
    <>
      <PageHead title="Documents" actions={owner && <button className="btn btn-main" onClick={register}><FileUp className="size-4" />Register a document</button>}>
        {owner ? "Each document keeps its untouched original and a marked copy to share instead."
          : "Analysts see a document's layout and marked positions. The text stays with its owner."}
      </PageHead>
      <LoadState query={query} />
      {query.data?.length === 0 && (
        <div className="border-y border-line py-16 text-center">
          <h2>No documents yet</h2>
          <p className="mt-1 mb-5 text-mute">{owner ? "Start with your own PDF, or try the sample brief." : "They appear here once an owner registers them."}</p>
          {owner && <button className="btn btn-main" onClick={register}>Register a document</button>}
        </div>
      )}
      <ul className="grid grid-cols-2 gap-x-5 gap-y-10 rounded-2xl bg-canvas p-5 empty:hidden sm:grid-cols-3 sm:gap-x-9 sm:p-9 xl:grid-cols-4">
        {query.data?.map((d) => (
          <li key={d.id}>
            <DocLink id={d.id} className="group block">
              <GhostPage map={d.page_map} marked={d.marked_rects} label={`Layout of ${d.title}`} morph={`page-${d.id}`} className="w-full transition-transform duration-[420ms] ease-settle group-hover:-translate-y-1.5" />
              <h2 className="mt-4 text-base! leading-snug font-medium!">{d.title}</h2>
              <p className="mt-0.5 text-sm text-mute">
                {plural(d.page_count, "page")}, {d.markers ? plural(d.markers, "marked line") : "no marked lines"}<br />
                {owner ? `Registered ${when(d.created_at)}` : `Owned by ${d.owner}`}
              </p>
            </DocLink>
          </li>
        ))}
      </ul>
      {owner && params.has("register") && <Register sampleFirst={params.get("register") === "sample"} onClose={() => setParams({}, { replace: true })} />}
    </>
  );
}

function Register({ onClose, sampleFirst }: { onClose: () => void; sampleFirst: boolean }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [over, setOver] = useState(false);
  const choose = (f: File | null | undefined) => {
    if (!f) return;
    setFile(f);
    setTitle((t) => t || f.name.replace(/\.pdf$/i, "").replaceAll("_", " "));
    save.reset();
  };
  const save = useMutation({
    mutationFn: () => { const body = new FormData(); body.set("title", title); body.set("file", file!); return api<DocumentDetail>("/documents", "POST", body); },
    onSuccess: (d) => {
      client.setQueryData(["document", d.id], d);
      for (const k of ["documents", "overview", "audit"]) client.invalidateQueries({ queryKey: [k] });
      navigate(`/documents/${d.id}`);
    },
  });
  const sample = useMutation({ mutationFn: () => fetchFile("/documents/sample", "Project_Aurora_brief.pdf"), onSuccess: choose });
  const asked = useRef(false);
  useEffect(() => { if (sampleFirst && !asked.current) { asked.current = true; sample.mutate(); } }, [sampleFirst, sample]);
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); choose(e.dataTransfer.files[0]); };
  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate(); };
  const error = save.error ?? sample.error;

  return (
    <Modal onClose={onClose} label="Register a document">
      <form onSubmit={submit} className="grid gap-5 p-6 sm:p-7">
        <div className="pr-10"><h2 className="text-xl">Register a document</h2><p className="mt-1 text-mute">The original is stored exactly as you upload it.</p></div>
        <label onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
          className={`grid cursor-pointer place-items-center gap-1 rounded-xl border-[1.5px] border-dashed px-4 py-10 transition-colors text-center focus-within:border-ink ${over ? "border-mark bg-mark-tint" : "border-line-strong hover:border-mute"}`}>
          <FileUp className="mb-1 size-6 text-ink" strokeWidth={1.5} aria-hidden="true" />
          <span className="font-semibold break-all text-ink">{file ? file.name : "Choose a PDF or drop it here"}</span>
          <span className="text-sm text-mute">{file ? `${fileSize(file.size)}. Choose again to replace it.` : "Up to 10 MB and 50 pages"}</span>
          <input type="file" accept="application/pdf,.pdf" className="sr-only" onChange={(e) => choose(e.target.files?.[0])} />
        </label>
        {!file && <p className="-mt-2 text-sm text-mute">No PDF at hand? <button type="button" className="link" disabled={sample.isPending} onClick={() => sample.mutate()}>Use the Project Aurora sample</button></p>}
        <label><span className="label">Title</span><input className="field" value={title} maxLength={160} onChange={(e) => setTitle(e.target.value)} required placeholder="Project Aurora brief" /></label>
        {error && <Notice>{error.message}</Notice>}
        <button className="btn btn-main" disabled={!file || !title.trim() || save.isPending}>{save.isPending ? "Registering" : "Register document"}</button>
      </form>
    </Modal>
  );
}
