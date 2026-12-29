/** Mirrors services/knowledge/knowledge/api.py response shapes. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface DocumentSummary {
  id: string;
  title: string;
  kind: "policy" | "sop" | "playbook" | "product";
  version: string;
  allowed_roles: string[];
  status: string;
  updated_by: string;
  updated_at: string;
}

export interface DocumentDetail extends DocumentSummary {
  content: string;
  versions: { version: string; changed_by: string; changed_at: string }[];
}

export interface SearchResult {
  document_id: string;
  title: string;
  kind: string;
  version: string;
  excerpt: string;
  score: number;
  citation: string;
}

export interface Answer {
  answer: string | null;
  method: "extractive";
  message: string | null;
  citations: { document_id: string; title: string; citation: string; score: number }[];
}

export interface QueryLogEntry {
  id: number;
  actor: string;
  roles: string;
  query: string;
  hit_document_ids: string[];
  created_at: string;
}

export interface ListState {
  page: number;
  page_size: number;
  sort: string;
  direction: "asc" | "desc";
  q: string;
}
