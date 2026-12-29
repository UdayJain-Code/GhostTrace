import type { AuditRow, MatchType, PageWord, Status } from "./api";

export const TOKEN = /GT-[0-9a-f]{32}(?![0-9a-f])/gi;

/** The hidden copy of a code: 43 characters that show nothing, tucked inside a word. */
const HIDDEN = /[\ufe00-\ufe07](?:[\ufe08-\ufe0f][\ufe00-\ufe07]){21}/;
export const hasHidden = (text: string) => HIDDEN.test(text);
export const hasVisible = (text: string) => /GT-[0-9a-f]{32}(?![0-9a-f])/i.test(text);
export const withoutHidden = (text: string) => text.replace(/[\ufe00-\ufe0f]/g, "");
export const withoutVisible = (text: string) => text.replace(/\s*GT-[0-9a-f]{32}(?![0-9a-f])/gi, "");

/** The code as 43 values from 0 to 7: the same three-bit steps the hidden mark is written in. */
export function barsOf(token: string): number[] {
  const value = BigInt(`0x${token.slice(3)}`);
  return Array.from({ length: 43 }, (_, i) => Number((value >> BigInt(3 * (42 - i))) & 7n));
}
export function barsIn(text: string): number[] | null {
  const run = text.match(HIDDEN)?.[0];
  return run ? [...run].map((c) => (c.charCodeAt(0) - 0xfe00) & 7) : null;
}

export const matchName: Record<MatchType, string> = {
  MARKER: "Marker in the text", FILE_HASH: "Unchanged file", REVOKED_MARKER: "Revoked marker",
};
export const statusName: Record<Status, string> = { OPEN: "Open", REVIEWING: "In review", RESOLVED: "Resolved" };

export const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;

export function when(iso: string): string {
  const date = new Date(iso);
  const today = new Date().toDateString() === date.toDateString();
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return today ? `Today, ${time}` : `${date.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}, ${time}`;
}
export const utc = (iso: string) => new Date(iso).toISOString().slice(0, 19).replace("T", " ") + " UTC";

export const fileSize = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

/** Word range of the sentence around `index`: ends at . ! ? or where the layout breaks. */
export function sentenceAt(words: PageWord[], index: number): [number, number] {
  const breaks = (i: number) => {
    const a = words[i], b = words[i + 1];
    if (!b || /[.!?]["'”’)]?$/.test(a[0])) return true;
    const height = a[4] - a[2], next = b[4] - b[2];
    return Math.abs(height - next) > height * 0.12 || b[2] - a[4] > height * 0.45 || b[2] < a[2] - height;
  };
  let start = index, end = index;
  while (start > 0 && !breaks(start - 1)) start--;
  while (end < words.length - 1 && !breaks(end)) end++;
  return [start, end];
}

/** Who or what an audit entry is about. A detection is about the document: it never says who leaked it. */
export const subject = (row: AuditRow) => (/^(SHARE_|REVOKED_MARKER_SEEN)/.test(row.type) ? String(row.payload.title) : row.actor);

/** The rest of the sentence, after the subject. */
export function describe(row: AuditRow): string {
  const p = row.payload;
  switch (row.type) {
    case "DOCUMENT_REGISTERED": return `registered ${p.title}`;
    case "EXCERPT_MARKED": return `marked a line in ${p.title}, page ${p.page}`;
    case "MARKER_REVOKED": return `revoked a marker in ${p.title}`;
    case "POLICY_CHANGED": return p.allowed ? `allowed ${p.title} in ${p.destination}` : `disallowed ${p.title} in ${p.destination}`;
    case "DESTINATION_CREATED": return `added ${p.destination}`;
    case "DOCUMENT_DELETED": return `deleted ${p.title} and its files`;
    case "CONNECTION_CREATED": return `connected ${p.name} to ${p.destination}`;
    case "CONNECTION_REMOVED": return `disconnected ${p.name} from ${p.destination}`;
    case "REPORT_DOWNLOADED": return `downloaded the report for incident ${p.incident}`;
    case "FILE_DOWNLOADED": return `downloaded the ${p.kind === "ORIGINAL" ? "original" : "marked copy"} of ${p.title}`;
    case "SHARE_ALERTED": return p.incident ? `turned up in ${p.destination} and opened incident ${p.incident}` : `turned up in ${p.destination}, added to the same incident`;
    case "SHARE_ALLOWED": return `turned up in ${p.destination}, where it's allowed`;
    case "REVOKED_MARKER_SEEN": return `turned up in ${p.destination} with a revoked marker`;
    case "RESTRICTION_REQUESTED": return `asked for access to ${p.destination} to be restricted`;
    case "INCIDENT_UPDATED": return `${{ OPEN: "reopened", REVIEWING: "started reviewing", RESOLVED: "resolved" }[p.status as Status]} incident ${p.incident}`;
    default: return row.type.toLowerCase().replaceAll("_", " ");
  }
}
