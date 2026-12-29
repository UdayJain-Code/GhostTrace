import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Folder, Mail, Plug } from "lucide-react";
import { useState } from "react";
import { api, type Connection, type Destination, type User } from "../api";
import { when } from "../lib";
import { CopyButton, Modal, Notice, Segmented } from "./ui";

const live = (c: Connection) => !!c.last_seen_at && Date.now() - new Date(c.last_seen_at).getTime() < 40_000;

/** Real folders and mailboxes that report to this destination. */
export function Connections({ destination, user }: { destination: Destination; user: User }) {
  const client = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const query = useQuery({ queryKey: ["connections"], queryFn: () => api<Connection[]>("/connections"), refetchInterval: 4000 });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/connections/${id}`, "DELETE"),
    onSuccess: () => { setRemoving(null); for (const k of ["connections", "audit"]) client.invalidateQueries({ queryKey: [k] }); },
  });
  const here = query.data?.filter((c) => c.destination.id === destination.id) ?? [];
  return (
    <section>
      <h2>Real connections</h2>
      <p className="mt-0.5 mb-3 text-sm text-mute">Watch a folder or mailbox you're authorized to monitor. Alerts appear here as they happen.</p>
      {here.length > 0 && (
        <ul className="mb-3 divide-y divide-line border-y border-line">
          {here.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 text-sm">
              <span className={`size-2.5 rounded-full ${live(c) ? "bg-mark" : "border-2 border-line-strong"}`} />
              <span className="mr-auto"><span className="font-medium text-ink">{c.name}</span>
                <span className="block text-xs text-mute">{live(c) ? "Connected now" : c.last_seen_at ? `Last seen ${when(c.last_seen_at)}` : "Waiting for the connector to start"}</span></span>
              {user.role === "OWNER" && (removing === c.id
                ? <span className="flex gap-3"><button className="font-semibold text-alert underline underline-offset-3" onClick={() => remove.mutate(c.id)}>Disconnect</button><button className="font-semibold underline underline-offset-3" onClick={() => setRemoving(null)}>Keep</button></span>
                : <button className="font-semibold text-mute hover:text-ink" onClick={() => setRemoving(c.id)}>Remove</button>)}
            </li>
          ))}
        </ul>
      )}
      {remove.error && <div className="mb-3"><Notice>{remove.error.message}</Notice></div>}
      {user.role === "OWNER" ? <button className="btn" onClick={() => setAdding(true)}><Plug className="size-4" />Connect a folder or mailbox</button>
        : here.length === 0 && <p className="text-mute">None yet. A document owner can add one.</p>}
      {adding && <Add destination={destination} onClose={() => { setAdding(false); client.invalidateQueries({ queryKey: ["connections"] }); }} />}
    </section>
  );
}

function Add({ destination, onClose }: { destination: Destination; onClose: () => void }) {
  const client = useQueryClient();
  const [kind, setKind] = useState<"folder" | "mailbox">("folder");
  const create = useMutation({
    mutationFn: (name: string) => api<Connection>("/connections", "POST", { name, destination_id: destination.id }),
    onSuccess: () => { for (const k of ["connections", "audit"]) client.invalidateQueries({ queryKey: [k] }); },
  });
  const made = create.data;
  const status = useQuery({ queryKey: ["connections"], queryFn: () => api<Connection[]>("/connections"), refetchInterval: 2000, enabled: !!made });
  const joined = status.data?.some((c) => c.id === made?.id && live(c));
  const server = `--server ${location.origin} --key ${made?.key}`;
  const command = kind === "folder" ? `python ghosttrace_connector.py folder "PATH_TO_YOUR_FOLDER" ${server}`
    : `python ghosttrace_connector.py mailbox --host imap.gmail.com --user YOUR_ADDRESS ${server}`;
  return (
    <Modal onClose={onClose} label="Connect a folder or mailbox">
      <div className="grid gap-5 p-6 sm:p-7">
        <div className="pr-10"><h2 className="text-xl">Connect to {destination.name}</h2>
          <p className="mt-1 text-mute">{made ? "Two steps on the computer that can reach it. Python 3.9 or newer is all it needs." : "Whatever lands there is checked against this destination's rules."}</p></div>
        <Segmented label="What to watch" value={kind} onChange={setKind} options={[{ value: "folder", label: <><Folder className="size-4" />Folder</> }, { value: "mailbox", label: <><Mail className="size-4" />Mailbox</> }]} />
        {!made ? (
          <form className="grid gap-5" onSubmit={(e) => { e.preventDefault(); create.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
            <label><span className="label">Name</span><input name="name" className="field" maxLength={80} required placeholder="Team laptop" /></label>
            {create.error && <Notice>{create.error.message}</Notice>}
            <button className="btn btn-main" disabled={create.isPending}>Create connection</button>
          </form>
        ) : (
          <ol className="grid gap-4">
            <li><p className="label">1. Save the connector</p><a className="btn" href="/api/connect/connector.py" download><Download className="size-4" />Download ghosttrace_connector.py</a></li>
            <li><p className="label">2. Run this where you saved it</p>
              <pre className="mb-2 max-h-40 overflow-auto rounded-xl bg-canvas p-4 font-mono text-[12.5px] leading-relaxed [overflow-wrap:anywhere] whitespace-pre-wrap text-ink">{command}</pre>
              <CopyButton text={command} label="Copy command" />
              <p className="mt-2 text-sm text-mute">{kind === "folder" ? "Put in your folder's path. Files are only read." : "Put in the address. It asks for the password on your computer, never here. Gmail needs an app password. Mail stays unread."}</p>
            </li>
            <li role="status" className={`rounded-lg px-4 py-3 font-semibold ${joined ? "bg-mark-tint text-ink" : "bg-sunken text-body"}`}>
              {joined ? `Connected. Drop a marked ${kind === "folder" ? "file in the folder" : "line in an email"} to see an alert.` : "Waiting for the connector. The key is shown only this once."}</li>
          </ol>
        )}
      </div>
    </Modal>
  );
}
