export type Consumption = "inbox" | "done" | "snoozed" | "archived";
export type Processing = "pending" | "processing" | "ready" | "failed";
export type Action = "open" | "done" | "snooze" | "not_useful" | "archive";
export interface CaptureInput {
  source_type: "web_note" | "web_url" | "file_import" | "chrome_ext";
  source_url?: string;
  raw_title?: string;
  raw_content: string;
  user_intent?: string;
  metadata?: Record<string, unknown>;
}
export interface CaptureResult {
  memory_id: string;
  job_id: string;
  deduplicated: boolean;
}
export interface FeedbackRequest {
  action: Action;
  recall_event_id?: string;
  snooze_days?: number;
  snooze_until?: string;
}
interface Activity {
  consumption_status: Consumption;
  resurface_score: number;
  next_review_at: string | null;
  last_interacted_at: string | null;
}
export interface FeedbackResponse extends Activity {
  action: Action;
  memory_id: string;
  id: string;
  created_at: string;
  recall_event_id: string | null;
  snooze_until: string | null;
}
interface Summary {
  title: string;
  canonical_url: string | null;
  user_intent: string | null;
  ai_summary: string | null;
  tags: string[];
  created_at: string;
  consumption_status: Consumption;
}
export interface MemoryView extends Summary, Activity {
  id: string;
  raw_capture_id: string;
  cleaned_markdown: string;
  ai_key_points: string[] | null;
  ai_inferred_use_case: string | null;
  processing_status: Processing;
  updated_at: string;
}
export interface Related {
  memory_id: string;
  title: string;
  direction: "outgoing" | "incoming";
  relation_type: string;
  strength: number;
  reason: string;
}
export interface MemoryDetail extends MemoryView {
  ingestion_job: { last_error: string | null } | null;
  related_memories: Related[];
}
export interface SearchRequest {
  query: string;
  limit?: number;
  consumption_status?: Consumption[];
  tags?: string[];
}
export interface SearchHit extends Summary {
  memory_id: string;
  score: number;
  match_sources: ("dense" | "sparse")[];
  matched_snippet: string;
  related_memories: Related[];
}
export interface SearchResponse {
  query: string;
  items: SearchHit[];
  total: number;
}
export interface RecallCard extends Summary {
  memory_id: string;
  rank_position: number;
  recall_event_id: string;
  score: number;
  reason_text: string;
  next_review_at: string | null;
  evidence_memories: { memory_id: string; title: string; created_at: string }[];
}
export interface Daily {
  generated_at: string;
  cached: boolean;
  items: RecallCard[];
  total: number;
  completed?: boolean;
}
