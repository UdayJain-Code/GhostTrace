export type Role = "OWNER" | "ANALYST";
export type Decision = "ALERT" | "LOG_ONLY" | "REVIEW";
export type MatchType = "MARKER" | "FILE_HASH" | "REVOKED_MARKER";
export type Status = "OPEN" | "REVIEWING" | "RESOLVED";
export type Rect = [number, number, number, number];

export interface Session { user: User | null; demo: boolean }
export interface Source { id: string; title: string; deleted: boolean }
export interface Connection { id: string; name: string; destination: Destination; created_at: string; last_seen_at: string | null; key?: string }
export interface User { id: string; name: string; email: string; role: Role }
export interface PageMap { w: number; h: number; lines: Rect[] }
export interface Destination { id: string; name: string; kind: "INBOX" | "FOLDER" }
export interface DocumentCard {
  id: string; title: string; original_filename: string; owner: string; page_count: number; has_text: boolean;
  created_at: string; page_map: PageMap; markers: number; marked_rects: Rect[];
}
export interface FileInfo { sha256: string; size: number; created_at: string }
export interface Excerpt {
  id: string; page: number; start: number; end: number; rects: Rect[]; redacted: string; active: boolean;
  created_at: string; text: string | null; token: string | null; marked_line: string | null;
}
export interface DocumentDetail extends DocumentCard {
  is_owner: boolean; page_maps: PageMap[]; original: FileInfo; marked: FileInfo | null; excerpts: Excerpt[];
  policies: (Destination & { allowed: boolean | null })[];
}
export type PageWord = [string, number, number, number, number];
export interface Detection {
  id: string; document: Source; match_type: MatchType; carrier: "VISIBLE" | "HIDDEN" | null; decision: Decision; reason: string;
  evidence: string; matched_filename: string | null; page: number; page_count: number; page_map: PageMap; rects: Rect[] | null;
  policy: { destination: string; rule: string; rule_updated_at: string | null };
  incident?: { id: string; number: number } | null;
}
export interface IngestResult {
  id: string; destination: Destination; received_at: string; detections: Detection[]; hidden_matches: number;
  duplicate: boolean; unknown_tokens: number; notes: string[];
}
export interface RecentEvent { id: string; received_at: string; actor_ref: string | null; decisions: { title: string; decision: Decision }[] }
export interface Candidate { document: { id: string; title: string }; page: number; score: number; evidence: string }
export interface AuditRow {
  id: string; seq: number; type: string; actor: string; created_at: string; event_hash: string; prev_hash: string;
  payload: Record<string, string | number | boolean>;
}
export interface IncidentRow {
  id: string; number: number; status: Status; created_at: string; resolved_at: string | null;
  document: Source; destination: Destination; match_type: MatchType; reason: string;
  evidence: string; assignee: string | null; restriction_requested_at: string | null;
}
export interface IncidentDetail extends IncidentRow {
  resolution_note: string | null; actor_ref: string | null; detections: Detection[]; history: AuditRow[];
}
export interface Overview {
  documents: DocumentCard[]; destinations: Destination[]; open_incidents: number; reviewing_incidents: number;
  flows: { document_id: string; destination_id: string; decision: Decision; count: number }[];
  incidents: IncidentRow[]; activity: AuditRow[];
}
export interface Pulse { open: number; latest: IncidentRow | null }
export interface ValidationResult {
  cases: { input: string; destination: string; expected_match: string; expected_action: string; actual_match: string; actual_action: string; passed: boolean; ms: number }[];
  edge_cases: { input: string; expected: string; actual: string; passed: boolean }[];
  lookup: { runs: number; median_ms: number; p95_ms: number; markers: number; files: number; database: string };
}
export interface VerifyResult { intact: boolean; checked: number; broken_seq: number | null; head: string | null }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body && !form ? { "Content-Type": "application/json" } : undefined,
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "OFFLINE", "The server can't be reached. Check that it is running, then try again.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, data?.error?.code ?? "SERVER_ERROR", data?.error?.message ?? "The server hit a problem. Try again in a moment.");
  }
  return data as T;
}

export async function fetchFile(path: string, name: string): Promise<File> {
  const response = await fetch(`/api${path}`);
  if (!response.ok) throw new ApiError(response.status, "FILE_ERROR", "The file couldn't be loaded.");
  return new File([await response.blob()], name, { type: "application/pdf" });
}
